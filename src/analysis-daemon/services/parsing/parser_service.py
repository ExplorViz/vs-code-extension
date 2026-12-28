import threading
from dataclasses import dataclass
from pathlib import Path

from models.landscape.enums import Language
from models.landscape.models import MetricValue

from services.metrics_service import MAX_METRIC_FILE_BYTES, compute_line_metrics
from services.parsing.analyzer_factory import AnalyzerFactory


@dataclass
class CachedFileMetrics:
    mtime_ns: int
    size: int
    initial_metrics: dict[str, MetricValue] | None = None
    detailed_metrics: dict[str, MetricValue] | None = None


class ParserService:
    def __init__(self, factory: AnalyzerFactory | None = None) -> None:
        self._factory = factory or AnalyzerFactory()
        self._lock = threading.Lock()
        self._metrics_cache: dict[Path, CachedFileMetrics] = {}

    def get_initial_metrics(
        self,
        file_path: Path,
        language: Language,
    ) -> dict[str, MetricValue]:
        """Return size, lineCount, sloc, cloc and cyclomaticComplexity (cached by mtime_ns + size)."""
        try:
            st = file_path.stat()
        except OSError:
            return {}

        mtime_ns, size = st.st_mtime_ns, st.st_size

        with self._lock:
            entry = self._metrics_cache.get(file_path)
            if entry is not None:
                if entry.mtime_ns == mtime_ns and entry.size == size:
                    if entry.initial_metrics is not None:
                        return dict(entry.initial_metrics)
                else:
                    # File changed on disk -> lazily drop metrics for file
                    del self._metrics_cache[file_path]

        metrics: dict[str, MetricValue] = {
            "size": MetricValue(current=size),
        }

        if language != Language.LANGUAGE_UNSPECIFIED and size <= MAX_METRIC_FILE_BYTES:
            try:
                source_bytes = file_path.read_bytes()
            except OSError:
                return metrics

            analyzer = self._factory.get_analyzer(language, file_path)
            if analyzer is not None:
                tree = analyzer.parse(source_bytes)
                metrics.update(analyzer.compute_initial_metrics(tree, source_bytes))
            else:
                metrics.update(compute_line_metrics(source_bytes, language))

        with self._lock:
            existing = self._metrics_cache.get(file_path)
            if (
                existing is not None
                and existing.mtime_ns == mtime_ns
                and existing.size == size
            ):
                existing.initial_metrics = metrics
            else:
                self._metrics_cache[file_path] = CachedFileMetrics(
                    mtime_ns=mtime_ns,
                    size=size,
                    initial_metrics=metrics,
                    detailed_metrics=None,
                )

        return dict(metrics)

    def get_detailed_metrics(
        self,
        file_path: Path,
        language: Language,
    ) -> dict[str, MetricValue]:
        analyzer = self._factory.get_analyzer(language, file_path)
        if analyzer is None:
            return {}

        try:
            st = file_path.stat()
        except OSError:
            return {}

        mtime_ns, size = st.st_mtime_ns, st.st_size
        if size > MAX_METRIC_FILE_BYTES:
            return {}

        with self._lock:
            entry = self._metrics_cache.get(file_path)
            if entry is not None:
                if entry.mtime_ns == mtime_ns and entry.size == size:
                    if entry.detailed_metrics is not None:
                        return dict(entry.detailed_metrics)
                else:
                    del self._metrics_cache[file_path]

        try:
            source_bytes = file_path.read_bytes()
        except OSError:
            return {}

        tree = analyzer.parse(source_bytes)
        detailed = analyzer.compute_detailed_metrics(tree, source_bytes)

        with self._lock:
            existing = self._metrics_cache.get(file_path)
            if (
                existing is not None
                and existing.mtime_ns == mtime_ns
                and existing.size == size
            ):
                existing.detailed_metrics = detailed
            else:
                self._metrics_cache[file_path] = CachedFileMetrics(
                    mtime_ns=mtime_ns,
                    size=size,
                    initial_metrics=None,
                    detailed_metrics=detailed,
                )

        return dict(detailed)

    def invalidate(self, file_path: Path) -> None:
        with self._lock:
            self._metrics_cache.pop(file_path, None)

    def prune_missing(self, valid_paths: set[Path]) -> None:
        """Evict cached entries for files that no longer exist after a full rebuild."""
        with self._lock:
            stale = [path for path in self._metrics_cache if path not in valid_paths]
            for path in stale:
                del self._metrics_cache[path]

    def clear(self) -> None:
        with self._lock:
            self._metrics_cache.clear()
