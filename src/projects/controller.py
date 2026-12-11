from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.projects.models import ProjectModel


def get_project(project_id: int, user_id: int, db: Session) -> ProjectModel:
    project = db.scalar(select(ProjectModel).where(ProjectModel.id == project_id, ProjectModel.user_id == user_id))
    if project is None:
        raise HTTPException(404, detail="Project not found.")
    return project


def list_projects(user_id: int, db: Session) -> list[ProjectModel]:
    query = select(ProjectModel).where(ProjectModel.user_id == user_id).order_by(func.lower(ProjectModel.name), ProjectModel.id)
    return list(db.scalars(query))


def save_project(project: ProjectModel, name: str, db: Session) -> ProjectModel:
    owner_id = project.user_id
    project.name = name
    db.add(project)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        duplicate = db.scalar(
            select(ProjectModel.id).where(ProjectModel.user_id == owner_id, ProjectModel.name == name),
        )
        if duplicate is not None:
            raise HTTPException(409, detail="You already have a project with that name.") from None
        raise
    return project
