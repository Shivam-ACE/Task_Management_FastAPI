from typing import Annotated

from pydantic import BaseModel, PositiveInt, StringConstraints, model_validator


TaskTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
TaskDescription = Annotated[str, StringConstraints(max_length=5000)]


class TaskDTO(BaseModel):
    title: TaskTitle
    description: TaskDescription
    is_completed: bool = False
    project_id: PositiveInt | None = None


class TaskPatchDTO(BaseModel):
    title: TaskTitle | None = None
    description: TaskDescription | None = None
    is_completed: bool | None = None
    project_id: PositiveInt | None = None

    @model_validator(mode="after")
    def require_changes(self):
        if not self.model_fields_set:
            raise ValueError("Provide at least one task field.")
        if any(getattr(self, field) is None for field in self.model_fields_set - {"project_id"}):
            raise ValueError("Only project_id may be null.")
        return self


class TaskResponseDTO(BaseModel):
    id: int
    title: str
    description: str
    is_completed: bool
    user_id: int = 0
    project_id: int | None
