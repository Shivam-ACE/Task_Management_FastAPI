from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.projects.controller import get_project
from src.tasks.dtos import TaskDTO, TaskPatchDTO
from src.tasks.models import TaskModel
from src.user.models import UserModel


def create_task(body: TaskDTO, db: Session, user: UserModel) -> TaskModel:
    return _save_task(TaskModel(user_id=user.id), body.model_dump(), db)


def get_all_tasks(db: Session, user: UserModel) -> list[TaskModel]:
    return list(db.scalars(select(TaskModel).where(TaskModel.user_id == user.id).order_by(TaskModel.id.desc())))


def get_task_by_id(task_id: int, db: Session, user: UserModel) -> TaskModel:
    task = db.scalar(select(TaskModel).where(TaskModel.id == task_id, TaskModel.user_id == user.id))
    if task is None:
        raise HTTPException(404, detail="Task not found.")
    return task


def delete_task_by_id(task_id: int, db: Session, user: UserModel) -> None:
    task = get_task_by_id(task_id, db, user)
    db.delete(task)
    db.commit()


def update_task(task_id: int, body: TaskDTO | TaskPatchDTO, db: Session, user: UserModel) -> TaskModel:
    task = get_task_by_id(task_id, db, user)
    changes = body.model_dump(exclude_unset=isinstance(body, TaskPatchDTO))
    if "project_id" not in body.model_fields_set:
        changes.pop("project_id", None)
    return _save_task(task, changes, db)


def _save_task(task: TaskModel, changes: dict, db: Session) -> TaskModel:
    project_id = changes.get("project_id")
    owner_id = task.user_id
    if project_id is not None:
        get_project(project_id, owner_id, db)
    for field, value in changes.items():
        setattr(task, field, value)
    db.add(task)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        if project_id is not None:
            # A project may have been deleted between validation and saving the task.
            get_project(project_id, owner_id, db)
        raise
    return task
