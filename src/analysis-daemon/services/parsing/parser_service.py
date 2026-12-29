import threading
from dataclasses import dataclass
from pathlib import Path

from models.landscape.enums import Language
from models.landscape.file_detailed_data import FileDetailedDto
from models.landscape.models import MetricValue

from services.metrics_service import MAX_METRIC_FILE_BYTES, compute_line_metrics
from services.parsing.analyzer_factory import AnalyzerFactory


@dataclass
class CachedFileMetrics:
    mtime_ns: int
    size: int
    initial_metrics: dict[str, MetricValue] | None = None
    file_detailed_data: FileDetailedDto | None = None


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
                    file_detailed_data=None,
                )

        return dict(metrics)

    @staticmethod
    def _empty_file_detailed_data(
        file_path: Path,
        language: Language,
        initial_metrics: dict[str, MetricValue] | None = None,
    ) -> FileDetailedDto:
        return FileDetailedDto(
            name=file_path.name,
            language=language.value,
            metrics={k: v.current for k, v in (initial_metrics or {}).items()},
        )

    def get_file_detailed_data(
        self,
        file_path: Path,
        language: Language,
    ) -> FileDetailedDto:
        analyzer = self._factory.get_analyzer(language, file_path)
        if analyzer is None:
            with self._lock:
                entry = self._metrics_cache.get(file_path)
                cached_initial = entry.initial_metrics if entry else None
            return self._empty_file_detailed_data(file_path, language, cached_initial)

        try:
            st = file_path.stat()
        except OSError:
            return self._empty_file_detailed_data(file_path, language)

        mtime_ns, size = st.st_mtime_ns, st.st_size
        cached_initial: dict[str, MetricValue] | None = None

        with self._lock:
            entry = self._metrics_cache.get(file_path)
            if entry is not None:
                if entry.mtime_ns == mtime_ns and entry.size == size:
                    if entry.file_detailed_data is not None:
                        return entry.file_detailed_data
                    cached_initial = entry.initial_metrics
                else:
                    del self._metrics_cache[file_path]

        if size > MAX_METRIC_FILE_BYTES:
            return self._empty_file_detailed_data(file_path, language, cached_initial)

        try:
            source_bytes = file_path.read_bytes()
        except OSError:
            return self._empty_file_detailed_data(file_path, language, cached_initial)

        tree = analyzer.parse(source_bytes)
        detailed = analyzer.compute_file_detailed_data(tree, source_bytes)

        if not detailed.name:
            detailed.name = file_path.name
        if not detailed.language:
            detailed.language = language.value
        if not detailed.metrics and cached_initial:
            detailed.metrics = {k: v.current for k, v in cached_initial.items()}

        with self._lock:
            existing = self._metrics_cache.get(file_path)
            if (
                existing is not None
                and existing.mtime_ns == mtime_ns
                and existing.size == size
            ):
                existing.file_detailed_data = detailed
            else:
                self._metrics_cache[file_path] = CachedFileMetrics(
                    mtime_ns=mtime_ns,
                    size=size,
                    initial_metrics=None,
                    file_detailed_data=detailed,
                )

        return detailed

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
