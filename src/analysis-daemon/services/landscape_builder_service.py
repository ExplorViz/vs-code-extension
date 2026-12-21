from itertools import count
from pathlib import Path
from urllib.parse import unquote, urlparse

import pathspec
from models.landscape.enums import Language, ModelType, TypeOfAnalysis
from models.landscape.models import Building, City, District, FlatLandscape

DEFAULT_IGNORED_DIRS = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        "node_modules",
        "__pycache__",
        ".venv",
        "venv",
        ".idea",
        ".vscode",
        "dist",
        "build",
        "target",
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

    def build_from_workspace(
        self,
        workspace_uri_or_path: str | Path,
        landscape_token: str = "workspace",
    ) -> FlatLandscape:
        root_path = self._resolve_path(workspace_uri_or_path)
        if not root_path.is_dir():
            raise ValueError(f"Workspace path is not a valid directory: {root_path}")

        gitignore_spec = self._load_gitignore(root_path) if self.use_gitignore else None

        id_counter = count(1)
        city_id = str(next(id_counter))
        districts: dict[str, District] = {}
        buildings: dict[str, Building] = {}
        root_district_ids: list[str] = []
        root_building_ids: list[str] = []

        self._walk_directory(
            current_dir=root_path,
            root_path=root_path,
            city_id=city_id,
            parent_district_id=None,
            id_counter=id_counter,
            gitignore_spec=gitignore_spec,
            districts=districts,
            buildings=buildings,
            child_district_ids=root_district_ids,
            child_building_ids=root_building_ids,
        )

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

        return FlatLandscape(
            landscape_token=landscape_token,
            cities={city.id: city},
            districts=districts,
            buildings=buildings,
        )

    def _walk_directory(
        self,
        current_dir: Path,
        root_path: Path,
        city_id: str,
        parent_district_id: str | None,
        id_counter: count,
        gitignore_spec: pathspec.PathSpec | None,
        districts: dict[str, District],
        buildings: dict[str, Building],
        child_district_ids: list[str],
        child_building_ids: list[str],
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

            entity_id = str(next(id_counter))

            if is_dir:
                sub_district_ids: list[str] = []
                sub_building_ids: list[str] = []

                self._walk_directory(
                    current_dir=entry,
                    root_path=root_path,
                    city_id=city_id,
                    parent_district_id=entity_id,
                    id_counter=id_counter,
                    gitignore_spec=gitignore_spec,
                    districts=districts,
                    buildings=buildings,
                    child_district_ids=sub_district_ids,
                    child_building_ids=sub_building_ids,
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
                building = Building(
                    id=entity_id,
                    name=entry.name,
                    fqn=rel_posix,
                    type=ModelType.CODE,
                    origin_of_data=TypeOfAnalysis.STATIC,
                    parent_city_id=city_id,
                    parent_district_id=parent_district_id,
                    language=self._detect_language(entry),
                )
                buildings[building.id] = building
                child_building_ids.append(building.id)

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
    def _resolve_path(uri_or_path: str | Path) -> Path:
        if isinstance(uri_or_path, Path):
            return uri_or_path.resolve()

        if uri_or_path.startswith("file://"):
            parsed = urlparse(uri_or_path)
            raw_path = unquote(parsed.path)
            if len(raw_path) >= 3 and raw_path[0] == "/" and raw_path[2] == ":":
                raw_path = raw_path[1]
            return Path(raw_path).resolve()

        return Path(uri_or_path).resolve()
