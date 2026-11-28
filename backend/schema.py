"""Formal Pydantic schemas for structured house requirements, 2D layout, and 3D transfer."""
from __future__ import annotations

from typing import Dict, List, Literal, Optional, Tuple
from pydantic import BaseModel, Field, field_validator, model_validator

UnitType = Literal["feet", "meters"]
DirectionType = Literal["north", "south", "east", "west"]
PlacementType = Literal[
    "north", "south", "east", "west",
    "northeast", "northwest", "southeast", "southwest",
    "center", "near_entrance",
]
RoomKind = Literal[
    "living_room", "master_bedroom", "bedroom", "bathroom", "kitchen",
    "dining_room", "balcony", "utility", "storage", "parking", "study", "foyer", "hallway",
]
HouseKind = Literal["1BHK", "2BHK", "3BHK", "4BHK", "custom"]
FloorplanStyleType = Literal["architectural_bw", "architectural_warm", "blueprint", "color_coded"]


class PlotSpec(BaseModel):
    width: float = Field(..., gt=0, le=500)
    length: float = Field(..., gt=0, le=500)
    unit: UnitType = "feet"
    width_m: float = Field(..., gt=0)
    length_m: float = Field(..., gt=0)
    area_sqft: float = Field(..., gt=0)
    area_sqm: float = Field(..., gt=0)


class RoomRequirement(BaseModel):
    type: RoomKind
    label: str
    count: int = Field(1, ge=1, le=12)
    preferred_width: Optional[float] = Field(default=None, gt=0)
    preferred_length: Optional[float] = Field(default=None, gt=0)
    preferred_unit: Optional[UnitType] = None
    preferred_width_m: Optional[float] = Field(default=None, gt=0)
    preferred_length_m: Optional[float] = Field(default=None, gt=0)
    dimensions_explicit: bool = False
    placement: Optional[PlacementType] = None
    adjacent_to: List[str] = Field(default_factory=list)


class StylePreferences(BaseModel):
    floorplan: FloorplanStyleType = "architectural_bw"
    show_furniture: bool = True
    color_mode: Literal["neutral", "color_coded"] = "neutral"
    interior: str = "modern"
    wall_color: str = "white"
    floor_material: str = "wood"
    sofa_color: Optional[str] = None
    cabinet_color: Optional[str] = None


class HouseRequirements(BaseModel):
    prompt: str
    house_type: HouseKind = "2BHK"
    floor_count: int = Field(1, ge=1, le=20)
    plot: PlotSpec
    entrance_direction: DirectionType = "east"
    rooms: List[RoomRequirement]
    style: StylePreferences = Field(default_factory=StylePreferences)
    assumptions: List[str] = Field(default_factory=list)
    conflicts: List[str] = Field(default_factory=list)
    unsupported_features: List[str] = Field(default_factory=list)
    provider_used: str = "local_nlp_parser"

    @field_validator("rooms")
    @classmethod
    def check_rooms_non_empty(cls, v: List[RoomRequirement]) -> List[RoomRequirement]:
        if not v:
            raise ValueError("At least one room is required.")
        return v


class WallSegment(BaseModel):
    id: str
    start: Tuple[float, float]
    end: Tuple[float, float]
    thickness: float = Field(..., gt=0.05, le=0.6)
    height: float = Field(..., ge=0.8, le=6.0)
    kind: Literal["exterior", "interior"]
    ext_start: float = 0.0
    ext_end: float = 0.0


class OpeningSpec(BaseModel):
    id: str
    wall: str
    type: Literal["door", "window", "slider", "opening", "garage_door"]
    pos: Tuple[float, float]
    lo: float
    hi: float
    width: float = Field(..., gt=0.2)
    sill: float = Field(0.0, ge=0.0)
    head: float = Field(..., gt=0.5)
    hinge: Optional[Literal["lo", "hi"]] = None
    swing: int = 0
    is_main_entrance: bool = False
    connects: List[str] = Field(default_factory=list)
    note: str = ""


class RoomGeometry(BaseModel):
    id: str
    name: str
    type: RoomKind
    rect: Tuple[float, float, float, float]  # x0, y0, x1, y1 in meters
    polygon: List[Tuple[float, float]]
    width_m: float
    length_m: float
    area_m2: float
    area_sqft: float
    floor: Literal["oak", "walnut", "tile", "paver", "concrete", "marble"] = "oak"
    conditioned: bool = True
    furnished: bool = True
    label: Tuple[float, float]
    dimensions_explicit: bool = False
    requested_width_m: Optional[float] = None
    requested_length_m: Optional[float] = None


class FixtureSpec(BaseModel):
    id: str
    type: Literal["rect", "circle"]
    room: str
    rect: Optional[Tuple[float, float, float, float]] = None
    c: Optional[Tuple[float, float]] = None
    r: Optional[float] = None
    detail: str = ""
    facing: Tuple[float, float] = (0.0, -1.0)
    h: float = 0.75
    label: str = ""
    color: Optional[str] = None


class ValidationReport(BaseModel):
    valid: bool
    checks: Dict[str, bool]
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    reachable_rooms: List[str] = Field(default_factory=list)
    unreachable_rooms: List[str] = Field(default_factory=list)


class HouseLayout(BaseModel):
    generation_id: str
    name: str
    house_type: HouseKind
    units: UnitType
    wall_height_m: float
    plot_width_m: float
    plot_length_m: float
    plot_area_m2: float
    plot_area_sqft: float
    footprint_bounds_m: Tuple[float, float, float, float]
    footprint_width_m: float
    footprint_length_m: float
    built_up_area_m2: float
    built_up_area_sqft: float
    entrance_direction: DirectionType
    variant_index: int = 0
    variant_note: str = ""
    rooms: List[RoomGeometry]
    walls: List[WallSegment]
    openings: List[OpeningSpec]
    fixtures: List[FixtureSpec]
    style: StylePreferences
    validation: ValidationReport
    assumptions: List[str] = Field(default_factory=list)
    conflicts: List[str] = Field(default_factory=list)
    provider_used: str = "local_nlp_parser"
    layout_algorithm: str = "constraint_zoned_architectural_solver"

    @model_validator(mode="after")
    def validate_bounds(self) -> "HouseLayout":
        if self.footprint_width_m > self.plot_width_m + 0.05 or self.footprint_length_m > self.plot_length_m + 0.05:
            raise ValueError("Building footprint exceeds plot bounds.")
        return self
