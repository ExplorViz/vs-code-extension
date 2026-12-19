from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from .enums import CommitComparison, EditingState, Language, ModelType, TypeOfAnalysis


class CamelModel(BaseModel):
    """Base model that serializes to camelCase JSON while using snake_case in Python."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
    )


class MetricValue(CamelModel):
    current: float | None
    previous: float | None = None


class FlatBaseModel(CamelModel):
    id: str
    name: str
    fqn: str | None = None
    type: ModelType
    telemetry_key: str | None = None
    origin_of_data: TypeOfAnalysis | None = None
    commit_comparison: CommitComparison | None = None
    editing_state: EditingState | None = None
    is_placeholder: bool | None = None
    aging_factor: float | None = None
    last_action: CommitComparison | None = None


class City(FlatBaseModel):
    building_ids: list[str] = Field(default_factory=list)
    district_ids: list[str] = Field(default_factory=list)
    all_contained_building_ids: list[str] = Field(default_factory=list)
    all_contained_district_ids: list[str] = Field(default_factory=list)


class District(FlatBaseModel):
    parent_city_id: str
    parent_district_id: str | None = None
    district_ids: list[str] = Field(default_factory=list)
    building_ids: list[str] = Field(default_factory=list)


class Building(FlatBaseModel):
    parent_city_id: str
    parent_district_id: str | None = None
    language: Language | None = None
    metrics: dict[str, MetricValue] | None = None


class FlatLandscape(CamelModel):
    landscape_token: str
    cities: dict[str, City] = Field(default_factory=dict)
    districts: dict[str, District] = Field(default_factory=dict)
    buildings: dict[str, Building] = Field(default_factory=dict)
