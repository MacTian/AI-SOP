"""SOP YAML schema definitions using Pydantic."""

from pydantic import BaseModel, Field, field_validator, model_validator

from backend.config import settings


class StepRule(BaseModel):
    """Detection rule for a single SOP step."""
    expected_objects: list[str] = Field(default_factory=list)
    expected_gestures: list[str] = Field(default_factory=list)  # grab, point, pick_up, put_down, open
    expected_actions: list[str] = Field(default_factory=list)
    min_confidence: float = Field(default=0.5, ge=0, le=1)
    required_count: int = Field(default=1, ge=1, le=100)
    confirm_frames: int = Field(
        default_factory=lambda: int(settings.default_confirm_frames),
        ge=1,
        le=10000,
    )  # consecutive matching frames needed to confirm step completion


class SopStep(BaseModel):
    """A single step in an SOP procedure."""
    step_id: str
    name: str
    description: str = ""
    order: int
    estimated_duration: int = Field(default=0, ge=0)  # seconds
    timeout: int = Field(default=300, ge=0)
    rule: StepRule = Field(default_factory=StepRule)
    is_optional: bool = False

    @field_validator("step_id")
    @classmethod
    def validate_step_id(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("step_id must not be blank")
        return value


class SopDefinition(BaseModel):
    """Full SOP definition loaded from YAML."""
    sop_id: str
    name: str
    version: str = "1.0"
    description: str = ""
    steps: list[SopStep] = Field(min_length=1)
    # Positive values enforce a whole-SOP deadline; 0 disables the limit.
    max_total_duration: int = Field(default=3600, ge=0, le=86400)

    @model_validator(mode="after")
    def validate_unique_step_ids(self):
        ids = [step.step_id for step in self.steps]
        if len(ids) != len(set(ids)):
            raise ValueError("step_id values must be unique within a SOP")
        return self
