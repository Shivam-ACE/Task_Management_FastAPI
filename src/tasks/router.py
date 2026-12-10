from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from src.tasks import controller
from src.tasks.dtos import TaskDTO, TaskPatchDTO, TaskResponseDTO
from src.user.models import UserModel
from src.utils.db import get_db
from src.utils.helpers import is_authenticated


task_routes = APIRouter(prefix="/tasks", tags=["Tasks"])


@task_routes.post("/create", response_model=TaskResponseDTO, status_code=status.HTTP_201_CREATED)
def create_task(body: TaskDTO, db: Session = Depends(get_db), user: UserModel = Depends(is_authenticated)):
    return controller.create_task(body, db, user)


@task_routes.get("/all", response_model=list[TaskResponseDTO])
def get_all_tasks(db: Session = Depends(get_db), user: UserModel = Depends(is_authenticated)):
    return controller.get_all_tasks(db, user)


@task_routes.get("/{task_id}", response_model=TaskResponseDTO)
def get_task_by_id(task_id: int, db: Session = Depends(get_db), user: UserModel = Depends(is_authenticated)):
    return controller.get_task_by_id(task_id, db, user)


@task_routes.delete("/delete/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task_by_id(task_id: int, db: Session = Depends(get_db), user: UserModel = Depends(is_authenticated)):
    return controller.delete_task_by_id(task_id, db, user)


@task_routes.put("/update/{task_id}", response_model=TaskResponseDTO, status_code=status.HTTP_201_CREATED)
def update_task(
    task_id: int, body: TaskDTO, db: Session = Depends(get_db), user: UserModel = Depends(is_authenticated),
):
    return controller.update_task(task_id, body, db, user)


@task_routes.patch("/{task_id}", response_model=TaskResponseDTO)
def patch_task(
    task_id: int, body: TaskPatchDTO, db: Session = Depends(get_db), user: UserModel = Depends(is_authenticated),
):
    return controller.update_task(task_id, body, db, user)
