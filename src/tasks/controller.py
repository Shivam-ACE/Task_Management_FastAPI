from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.tasks.dtos import TaskDTO, TaskPatchDTO
from src.tasks.models import TaskModel
from src.user.models import UserModel


def create_task(body: TaskDTO, db: Session, user: UserModel) -> TaskModel:
    task = TaskModel(**body.model_dump(), user_id=user.id)
    db.add(task)
    db.commit()
    return task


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
    for field, value in changes.items():
        setattr(task, field, value)
    db.commit()
    return task
