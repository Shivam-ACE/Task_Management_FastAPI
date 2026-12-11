from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from src.projects import controller
from src.projects.dtos import ProjectDTO, ProjectResponseDTO
from src.projects.models import ProjectModel
from src.user.models import UserModel
from src.utils.db import get_db
from src.utils.helpers import is_authenticated


project_routes = APIRouter(prefix="/projects", tags=["Projects"])


@project_routes.get("", response_model=list[ProjectResponseDTO])
def list_projects(user: UserModel = Depends(is_authenticated), db: Session = Depends(get_db)):
    return controller.list_projects(user.id, db)


@project_routes.post("", response_model=ProjectResponseDTO, status_code=status.HTTP_201_CREATED)
def create_project(body: ProjectDTO, user: UserModel = Depends(is_authenticated), db: Session = Depends(get_db)):
    return controller.save_project(ProjectModel(user_id=user.id), body.name, db)


@project_routes.patch("/{project_id}", response_model=ProjectResponseDTO)
def rename_project(
    project_id: int, body: ProjectDTO, user: UserModel = Depends(is_authenticated), db: Session = Depends(get_db),
):
    project = controller.get_project(project_id, user.id, db)
    return controller.save_project(project, body.name, db)


@project_routes.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: int, user: UserModel = Depends(is_authenticated), db: Session = Depends(get_db)):
    project = controller.get_project(project_id, user.id, db)
    db.delete(project)
    db.commit()
