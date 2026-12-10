from typing import Annotated

from pydantic import BaseModel, StringConstraints, model_validator


TaskTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
TaskDescription = Annotated[str, StringConstraints(max_length=5000)]


class TaskDTO(BaseModel):
    title: TaskTitle
    description: TaskDescription
    is_completed: bool = False


class TaskPatchDTO(BaseModel):
    title: TaskTitle | None = None
    description: TaskDescription | None = None
    is_completed: bool | None = None

    @model_validator(mode="after")
    def require_changes(self):
        if not self.model_fields_set or any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Provide at least one task field and use non-null values.")
        return self


class TaskResponseDTO(BaseModel):
    id: int
    title: str
    description: str
    is_completed: bool
    user_id: int = 0
