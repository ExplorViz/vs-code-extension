import os
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import unquote, urlparse

import pathspec
from models.landscape.enums import Language, ModelType, TypeOfAnalysis
from models.landscape.models import Building, City, District, FlatLandscape, MetricValue

from services.parsing import parser_service

MetricTarget = tuple[str, Path, Language]

DEFAULT_IGNORED_DIRS = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        "node_modules",
        "__pycache__",
        ".venv",
        "venv",
        ".pytest_cache",
        ".mypy_cache",
        ".idea",
        ".vscode",
        "dist",
        "build",
        "out",
        "target",
        ".next",
        ".gradle",
    }
)

CODE_EXTENSIONS: dict[str, Language] = {
    "ts": Language.TYPESCRIPT,
    "tsx": Language.TYPESCRIPT,
    "js": Language.JAVASCRIPT,
    "jsx": Language.JAVASCRIPT,
    "java": Language.JAVA,
    "py": Language.PYTHON,
    "go": Language.GO,
    "cs": Language.CSHARP,
    "rs": Language.RUST,
    "kt": Language.KOTLIN,
    "kts": Language.KOTLIN,
    "php": Language.PHP,
    "swift": Language.SWIFT,
    "c": Language.C,
    "h": Language.C,
    "cpp": Language.CPP,
    "cxx": Language.CPP,
    "cc": Language.CPP,
    "hpp": Language.CPP,
    "hxx": Language.CPP,
}

TEXT_FILE_EXTENSIONS: frozenset[str] = frozenset(
    {
        # Plain text & docs
        "txt",
        "md",
        "rst",
        "adoc",
        "log",
        "license",
        "notice",
        "readme",
        # Configuration formats
        "conf",
        "cfg",
        "ini",
        "properties",
        "prefs",
        "env",
        "dotenv",
        "toml",
        "yaml",
        "yml",
        "json",
        "xml",
        # Infrastructure / tooling configs
        "gradle",
        "editorconfig",
        "gitignore",
        "gitattributes",
        "gitmodules",
        "dockerignore",
        "npmrc",
        "yarnrc",
        "pnpmrc",
        "eslintrc",
        "prettierrc",
        "stylelintrc",
        "babelrc",
        "htaccess",
        # CI / automation
        "workflow",
        # Data & text-based assets
        "csv",
        "tsv",
        "sql",
        # System / service configs
        "service",
        "socket",
        "timer",
    }
)


class LandscapeBuilderService:
    def __init__(
        self,
        ignored_dirs: set[str] | frozenset[str] = DEFAULT_IGNORED_DIRS,
        use_gitignore: bool = True,
    ) -> None:
        self.ignored_dirs = ignored_dirs
        self.use_gitignore = use_gitignore

    @staticmethod
    def city_id(root_name: str) -> str:
        return f"city:{root_name}"

    @staticmethod
    def district_id(rel_posix: str) -> str:
        return f"district:{rel_posix}"

    @staticmethod
    def building_id(rel_posix: str) -> str:
        return f"building:{rel_posix}"

    @staticmethod
    def normalize_rel_path(raw_rel: str) -> str:
        normalized = raw_rel.replace("\\", "/").strip("/")
        if not normalized or normalized == ".":
            return ""
        parts = normalized.split("/")
        if any(part in ("", ".", "..") for part in parts):
            return ""
        return normalized

    def build_structure_from_workspace(
        self,
        workspace_uri_or_path: str | Path,
        landscape_token: str = "workspace",
    ) -> tuple[FlatLandscape, list[MetricTarget]]:
        """Phase 1: Build Flat Landscape structure without metric computation."""
        root_path = self.resolve_path(workspace_uri_or_path)
        if not root_path.is_dir():
            raise ValueError(f"Workspace path is not a valid directory: {root_path}")

        gitignore_spec = self._load_gitignore(root_path) if self.use_gitignore else None

        city_id = self.city_id(root_path.name)
        districts: dict[str, District] = {}
        buildings: dict[str, Building] = {}
        root_district_ids: list[str] = []
        root_building_ids: list[str] = []
        metric_targets: list[MetricTarget] = []

        self._walk_directory(
            current_dir=root_path,
            root_path=root_path,
            city_id=city_id,
            parent_district_id=None,
            gitignore_spec=gitignore_spec,
            districts=districts,
            buildings=buildings,
            child_district_ids=root_district_ids,
            child_building_ids=root_building_ids,
            metric_targets=metric_targets,
        )

        parser_service.prune_missing({file_path for _, file_path, _ in metric_targets})

        city = City(
            id=city_id,
            name=root_path.name,
            fqn=root_path.name,
            type=ModelType.CODE,
            origin_of_data=TypeOfAnalysis.STATIC,
            district_ids=root_district_ids,
            building_ids=root_building_ids,
            all_contained_district_ids=list(districts.keys()),
            all_contained_building_ids=list(buildings.keys()),
        )

        landscape = FlatLandscape(
            landscape_token=landscape_token,
            cities={city.id: city},
            districts=districts,
            buildings=buildings,
        )
        return landscape, metric_targets

    def build_from_workspace(
        self,
        workspace_uri_or_path: str | Path,
        landscape_token: str = "workspace",
    ) -> FlatLandscape:
        landscape, metric_targets = self.build_structure_from_workspace(
            workspace_uri_or_path,
            landscape_token=landscape_token,
        )
        computed = self.compute_metrics_batch(metric_targets)
        self.apply_computed_metrics(landscape, computed, overwrite_existing=True)
        return landscape

    @staticmethod
    def compute_metrics_batch(
        metric_targets: list[MetricTarget],
        cancel_event: threading.Event | None = None,
    ) -> dict[str, dict[str, MetricValue]]:
        """Phase 2: Compute initial metrics into a dict without mutating the landscape."""

        if not metric_targets:
            return {}

        computed: dict[str, dict[str, MetricValue]] = {}

        if len(metric_targets) <= 16:
            for building_id, file_path, language in metric_targets:
                if cancel_event is not None and cancel_event.is_set():
                    return {}
                computed[building_id] = parser_service.get_initial_metrics(
                    file_path, language
                )
            return computed

        max_workers = min(8, os.cpu_count() or 4)

        def _measure(
            item: MetricTarget,
        ) -> tuple[str, dict[str, MetricValue]] | None:
            if cancel_event is not None and cancel_event.is_set():
                return None
            building_id, file_path, language = item
            return building_id, parser_service.get_initial_metrics(file_path, language)

        executor = ThreadPoolExecutor(max_workers=max_workers)
        try:
            futures = []
            for item in metric_targets:
                if cancel_event is not None and cancel_event.is_set():
                    return {}
                futures.append(executor.submit(_measure, item))

            for future in futures:
                if cancel_event is not None and cancel_event.is_set():
                    return {}
                result = future.result()
                if result is not None:
                    building_id, metrics = result
                    computed[building_id] = metrics
        finally:
            executor.shutdown(wait=True, cancel_futures=True)

        return computed

    @staticmethod
    def apply_computed_metrics(
        landscape: FlatLandscape,
        computed: dict[str, dict[str, MetricValue]],
        *,
        overwrite_existing: bool = False,
    ) -> bool:
        """Merge Phase 2 metrics under lightweight_lock without overwriting newer live-save metrics."""
        updated_any = False
        for building_id, metrics in computed.items():
            building = landscape.buildings.get(building_id)
            if building is None:
                continue
            if not overwrite_existing and building.metrics is not None:
                continue
            if building.metrics != metrics:
                building.metrics = metrics
                updated_any = True
        return updated_any

    def apply_file_changes(
        self,
        landscape: FlatLandscape,
        workspace_root: Path,
        created: list[str],
        deleted: list[str],
        modified: list[str] | None = None,
    ) -> tuple[FlatLandscape, bool]:
        if not landscape.cities:
            return landscape, False

        city_id, city = next(iter(landscape.cities.items()))
        gitignore_spec = (
            self._load_gitignore(workspace_root) if self.use_gitignore else None
        )
        changed = False

        for raw_rel in deleted:
            rel_posix = self.normalize_rel_path(raw_rel)
            if not rel_posix:
                continue

            parser_service.invalidate(workspace_root.joinpath(*rel_posix.split("/")))

            building_id = self.building_id(rel_posix)
            building = landscape.buildings.pop(building_id, None)
            if building is None:
                continue

            if building.parent_district_id is None:
                if building_id in city.building_ids:
                    city.building_ids.remove(building_id)
            else:
                parent = landscape.districts.get(building.parent_district_id)
                if parent is not None and building_id in parent.building_ids:
                    parent.building_ids.remove(building_id)

            if building_id in city.all_contained_building_ids:
                city.all_contained_building_ids.remove(building_id)

            changed = True

        for raw_rel in created:
            rel_posix = self.normalize_rel_path(raw_rel)
            if not rel_posix:
                continue

            parts = rel_posix.split("/")
            if self._is_ignored_path(parts, gitignore_spec):
                continue

            file_path = workspace_root.joinpath(*parts)
            if (
                not file_path.exists()
                or file_path.is_symlink()
                or not file_path.is_file()
            ):
                continue

            building_id = self.building_id(rel_posix)
            if building_id in landscape.buildings:
                continue

            parent_district_id = self._ensure_parent_districts(
                landscape=landscape,
                city=city,
                city_id=city_id,
                parent_parts=parts[:-1],
            )

            language = self._detect_language(file_path)
            building = Building(
                id=building_id,
                name=parts[-1],
                fqn=rel_posix,
                type=ModelType.CODE,
                origin_of_data=TypeOfAnalysis.STATIC,
                parent_city_id=city_id,
                parent_district_id=parent_district_id,
                language=language,
                metrics=parser_service.get_initial_metrics(file_path, language),
            )
            landscape.buildings[building_id] = building

            if parent_district_id is None:
                city.building_ids.append(building_id)
            else:
                landscape.districts[parent_district_id].building_ids.append(building_id)

            city.all_contained_building_ids.append(building_id)
            changed = True

        for raw_rel in modified or ():
            rel_posix = self.normalize_rel_path(raw_rel)
            if not rel_posix:
                continue

            building_id = self.building_id(rel_posix)
            building = landscape.buildings.get(building_id)
            if building is None:
                continue

            file_path = workspace_root.joinpath(*rel_posix.split("/"))
            if (
                not file_path.exists()
                or file_path.is_symlink()
                or not file_path.is_file()
            ):
                continue

            new_language = self._detect_language(file_path)
            new_metrics = parser_service.get_initial_metrics(file_path, new_language)

            if new_language != building.language or new_metrics != building.metrics:
                building.language = new_language
                building.metrics = new_metrics
                changed = True

        return landscape, changed

    def _walk_directory(
        self,
        current_dir: Path,
        root_path: Path,
        city_id: str,
        parent_district_id: str | None,
        gitignore_spec: pathspec.PathSpec | None,
        districts: dict[str, District],
        buildings: dict[str, Building],
        child_district_ids: list[str],
        child_building_ids: list[str],
        metric_targets: list[MetricTarget],
    ) -> None:
        entries = sorted(current_dir.iterdir(), key=lambda p: p.name.lower())

        for entry in entries:
            if entry.is_symlink():
                continue

            is_dir = entry.is_dir()
            if is_dir and entry.name in self.ignored_dirs:
                continue

            rel_posix = entry.relative_to(root_path).as_posix()

            if gitignore_spec is not None:
                match_path = f"{rel_posix}/" if is_dir else rel_posix
                if gitignore_spec.match_file(match_path):
                    continue

            if is_dir:
                entity_id = self.district_id(rel_posix)
                sub_district_ids: list[str] = []
                sub_building_ids: list[str] = []

                self._walk_directory(
                    current_dir=entry,
                    root_path=root_path,
                    city_id=city_id,
                    parent_district_id=entity_id,
                    gitignore_spec=gitignore_spec,
                    districts=districts,
                    buildings=buildings,
                    child_district_ids=sub_district_ids,
                    child_building_ids=sub_building_ids,
                    metric_targets=metric_targets,
                )

                district = District(
                    id=entity_id,
                    name=entry.name,
                    fqn=rel_posix,
                    type=ModelType.CODE,
                    origin_of_data=TypeOfAnalysis.STATIC,
                    parent_city_id=city_id,
                    parent_district_id=parent_district_id,
                    district_ids=sub_district_ids,
                    building_ids=sub_building_ids,
                )
                districts[district.id] = district
                child_district_ids.append(district.id)

            elif entry.is_file():
                entity_id = self.building_id(rel_posix)
                language = self._detect_language(entry)
                building = Building(
                    id=entity_id,
                    name=entry.name,
                    fqn=rel_posix,
                    type=ModelType.CODE,
                    origin_of_data=TypeOfAnalysis.STATIC,
                    parent_city_id=city_id,
                    parent_district_id=parent_district_id,
                    language=language,
                )
                buildings[building.id] = building
                child_building_ids.append(building.id)
                metric_targets.append((building.id, entry, language))

    def _ensure_parent_districts(
        self,
        landscape: FlatLandscape,
        city: City,
        city_id: str,
        parent_parts: list[str],
    ) -> str | None:
        parent_district_id: str | None = None

        for i, dir_name in enumerate(parent_parts):
            dir_rel = "/".join(parent_parts[: i + 1])
            district_id = self.district_id(dir_rel)
            if district_id not in landscape.districts:
                district = District(
                    id=district_id,
                    name=dir_name,
                    fqn=dir_rel,
                    type=ModelType.CODE,
                    origin_of_data=TypeOfAnalysis.STATIC,
                    parent_city_id=city_id,
                    parent_district_id=parent_district_id,
                    district_ids=[],
                    building_ids=[],
                )
                landscape.districts[district_id] = district
                if parent_district_id is None:
                    city.district_ids.append(district_id)
                else:
                    landscape.districts[parent_district_id].district_ids.append(
                        district_id
                    )
                city.all_contained_district_ids.append(district_id)

            parent_district_id = district_id

        return parent_district_id

    def _is_ignored_path(
        self,
        parts: list[str],
        gitignore_spec: pathspec.PathSpec | None,
    ) -> bool:
        for i in range(len(parts) - 1):
            if parts[i] in self.ignored_dirs:
                return True
            if gitignore_spec is not None:
                dir_rel = "/".join(parts[: i + 1])
                if gitignore_spec.match_file(f"{dir_rel}/"):
                    return True

        return bool(
            gitignore_spec is not None and gitignore_spec.match_file("/".join(parts))
        )

    @staticmethod
    def _load_gitignore(root_path: Path) -> pathspec.PathSpec | None:
        gitignore_file = root_path / ".gitignore"
        if not gitignore_file.is_file():
            return None
        lines = gitignore_file.read_text(encoding="utf-8", errors="ignore").splitlines()
        return pathspec.PathSpec.from_lines("gitwildmatch", lines)

    @staticmethod
    def _is_likely_text_file(file_path: Path, sample_bytes: int = 4096) -> bool:
        try:
            with file_path.open("rb") as f:
                chunk = f.read(sample_bytes)
        except OSError:
            return False

        if not chunk:
            return False

        try:
            text = chunk.decode("utf-8")
        except UnicodeDecodeError:
            return False

        for ch in text:
            if ch in ("\n", "\r", "\t"):
                continue
            code = ord(ch)
            if code < 32 or code == 127:
                return False

        return True

    @staticmethod
    def _detect_language(file_path: Path) -> Language:
        name = file_path.name.lower()

        if "." in name:
            ext = name.rsplit(".", 1)[-1]
            if ext in CODE_EXTENSIONS:
                return CODE_EXTENSIONS[ext]
            if ext in TEXT_FILE_EXTENSIONS:
                return Language.PLAINTEXT

        if LandscapeBuilderService._is_likely_text_file(file_path):
            return Language.PLAINTEXT

        return Language.LANGUAGE_UNSPECIFIED

    @staticmethod
    def resolve_path(uri_or_path: str | Path) -> Path:
        if isinstance(uri_or_path, Path):
            return uri_or_path.resolve()

        if uri_or_path.startswith("file://"):
            parsed = urlparse(uri_or_path)
            raw_path = unquote(parsed.path)
            if len(raw_path) >= 3 and raw_path[0] == "/" and raw_path[2] == ":":
                raw_path = raw_path[1:]
            return Path(raw_path).resolve()

        return Path(uri_or_path).resolve()
