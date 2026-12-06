"""Dashboard sign-in, organisation/app grouping, and user management."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import App, AppContainer, Organization, User, UserOrg, UserSession, get_db
from app.schemas import (
    AppOut,
    ContainerRef,
    LoginRequest,
    LoginResponse,
    NameIn,
    OrgOut,
    UserCreate,
    UserOut,
    UserUpdate,
)
from app.security.users import (
    ROLE_SUPER,
    ROLES,
    accessible_org_ids,
    create_session,
    current_token,
    current_user,
    delete_session,
    hash_password,
    require_super,
    verify_password,
)

router = APIRouter(prefix="/api/v1")


def _user_out(db: Session, user: User) -> UserOut:
    org_ids = sorted(db.scalars(select(UserOrg.org_id).where(UserOrg.user_id == user.id)))
    return UserOut(id=user.id, username=user.username, role=user.role, org_ids=org_ids)


def _clean_name(name: str) -> str:
    name = name.strip()
    if not name:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "name can't be empty")
    return name


# ---------- Sign-in ----------

@router.post("/auth/login", response_model=LoginResponse)
def login(body: LoginRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.username == body.username.strip()))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "wrong username or password")
    return LoginResponse(token=create_session(db, user), user=_user_out(db, user))


@router.post("/auth/logout")
def logout(token: str = Depends(current_token), db: Session = Depends(get_db)):
    delete_session(db, token)
    return {"ok": True}


@router.get("/auth/me", response_model=UserOut)
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _user_out(db, user)


# ---------- Organisations and apps ----------

@router.get("/orgs", response_model=list[OrgOut])
def list_orgs(user: User = Depends(current_user), db: Session = Depends(get_db)):
    allowed = accessible_org_ids(db, user)
    query = select(Organization).order_by(Organization.name)
    if allowed is not None:
        query = query.where(Organization.id.in_(allowed))
    orgs = db.scalars(query).all()

    apps = db.scalars(select(App).where(App.org_id.in_([o.id for o in orgs])).order_by(App.name)).all()
    members = db.scalars(
        select(AppContainer).where(AppContainer.app_id.in_([a.id for a in apps])).order_by(AppContainer.container_name)
    ).all()

    containers_by_app: dict[int, list[ContainerRef]] = {}
    for m in members:
        containers_by_app.setdefault(m.app_id, []).append(
            ContainerRef(agent_id=m.agent_id, container_name=m.container_name)
        )
    apps_by_org: dict[int, list[AppOut]] = {}
    for a in apps:
        apps_by_org.setdefault(a.org_id, []).append(
            AppOut(id=a.id, name=a.name, description=a.description, containers=containers_by_app.get(a.id, []))
        )
    return [
        OrgOut(id=o.id, name=o.name, description=o.description, apps=apps_by_org.get(o.id, [])) for o in orgs
    ]


@router.post("/orgs", response_model=OrgOut, dependencies=[Depends(require_super)])
def create_org(body: NameIn, db: Session = Depends(get_db)):
    org = Organization(name=_clean_name(body.name), description=body.description.strip())
    db.add(org)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "an organisation with that name already exists")
    return OrgOut(id=org.id, name=org.name, description=org.description, apps=[])


@router.patch("/orgs/{org_id}", response_model=OrgOut, dependencies=[Depends(require_super)])
def update_org(org_id: int, body: NameIn, db: Session = Depends(get_db)):
    org = db.get(Organization, org_id)
    if org is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "organisation not found")
    org.name = _clean_name(body.name)
    org.description = body.description.strip()
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "an organisation with that name already exists")
    return OrgOut(id=org.id, name=org.name, description=org.description, apps=[])


@router.delete("/orgs/{org_id}", dependencies=[Depends(require_super)])
def delete_org(org_id: int, db: Session = Depends(get_db)):
    org = db.get(Organization, org_id)
    if org is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "organisation not found")
    app_ids = list(db.scalars(select(App.id).where(App.org_id == org_id)))
    db.execute(delete(AppContainer).where(AppContainer.app_id.in_(app_ids)))
    db.execute(delete(App).where(App.org_id == org_id))
    db.execute(delete(UserOrg).where(UserOrg.org_id == org_id))
    db.delete(org)
    db.commit()
    return {"ok": True}


@router.post("/orgs/{org_id}/apps", response_model=AppOut, dependencies=[Depends(require_super)])
def create_app(org_id: int, body: NameIn, db: Session = Depends(get_db)):
    if db.get(Organization, org_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "organisation not found")
    app = App(org_id=org_id, name=_clean_name(body.name), description=body.description.strip())
    db.add(app)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "this organisation already has an app with that name")
    return AppOut(id=app.id, name=app.name, description=app.description, containers=[])


@router.patch("/apps/{app_id}", response_model=AppOut, dependencies=[Depends(require_super)])
def update_app(app_id: int, body: NameIn, db: Session = Depends(get_db)):
    app = db.get(App, app_id)
    if app is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "app not found")
    app.name = _clean_name(body.name)
    app.description = body.description.strip()
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "this organisation already has an app with that name")
    return AppOut(id=app.id, name=app.name, description=app.description, containers=[])


@router.delete("/apps/{app_id}", dependencies=[Depends(require_super)])
def delete_app(app_id: int, db: Session = Depends(get_db)):
    app = db.get(App, app_id)
    if app is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "app not found")
    db.execute(delete(AppContainer).where(AppContainer.app_id == app_id))
    db.delete(app)
    db.commit()
    return {"ok": True}


@router.post("/apps/{app_id}/containers", dependencies=[Depends(require_super)])
def add_container_to_app(app_id: int, body: ContainerRef, db: Session = Depends(get_db)):
    """A container belongs to at most one app, so adding it here moves it out of
    any app it was in before."""
    if db.get(App, app_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "app not found")
    existing = db.scalar(
        select(AppContainer).where(
            AppContainer.agent_id == body.agent_id, AppContainer.container_name == body.container_name
        )
    )
    if existing is None:
        db.add(AppContainer(app_id=app_id, agent_id=body.agent_id, container_name=body.container_name))
    else:
        existing.app_id = app_id
    db.commit()
    return {"ok": True}


@router.delete("/apps/{app_id}/containers/{agent_id}/{container_name}", dependencies=[Depends(require_super)])
def remove_container_from_app(app_id: int, agent_id: str, container_name: str, db: Session = Depends(get_db)):
    db.execute(
        delete(AppContainer).where(
            AppContainer.app_id == app_id,
            AppContainer.agent_id == agent_id,
            AppContainer.container_name == container_name,
        )
    )
    db.commit()
    return {"ok": True}


# ---------- Users ----------

def _check_role(role: str) -> str:
    if role not in ROLES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"role must be one of {sorted(ROLES)}")
    return role


def _check_password(password: str) -> str:
    if len(password) < 8:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "password must be at least 8 characters")
    return password


def _set_orgs(db: Session, user_id: int, org_ids: list[int]) -> None:
    valid = set(db.scalars(select(Organization.id).where(Organization.id.in_(org_ids))))
    db.execute(delete(UserOrg).where(UserOrg.user_id == user_id))
    for org_id in valid:
        db.add(UserOrg(user_id=user_id, org_id=org_id))


def _super_count(db: Session) -> int:
    return len(db.scalars(select(User.id).where(User.role == ROLE_SUPER)).all())


@router.get("/users", response_model=list[UserOut], dependencies=[Depends(require_super)])
def list_users(db: Session = Depends(get_db)):
    return [_user_out(db, u) for u in db.scalars(select(User).order_by(User.username))]


@router.post("/users", response_model=UserOut, dependencies=[Depends(require_super)])
def create_user(body: UserCreate, db: Session = Depends(get_db)):
    user = User(
        username=_clean_name(body.username),
        password_hash=hash_password(_check_password(body.password)),
        role=_check_role(body.role),
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "that username is taken")
    _set_orgs(db, user.id, body.org_ids)
    db.commit()
    return _user_out(db, user)


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(
    user_id: int, body: UserUpdate, actor: User = Depends(require_super), db: Session = Depends(get_db)
):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "user not found")
    if body.role is not None and _check_role(body.role) != user.role:
        if user.role == ROLE_SUPER and _super_count(db) == 1:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "can't demote the last super user")
        user.role = body.role
    if body.password:
        user.password_hash = hash_password(_check_password(body.password))
        if user.id != actor.id:  # sign them out everywhere; keep the admin's own session alive
            db.execute(delete(UserSession).where(UserSession.user_id == user.id))
    if body.org_ids is not None:
        _set_orgs(db, user.id, body.org_ids)
    db.commit()
    return _user_out(db, user)


@router.delete("/users/{user_id}")
def delete_user(user_id: int, actor: User = Depends(require_super), db: Session = Depends(get_db)):
    if user_id == actor.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "you can't delete your own account")
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "user not found")
    db.execute(delete(UserSession).where(UserSession.user_id == user_id))
    db.execute(delete(UserOrg).where(UserOrg.user_id == user_id))
    db.delete(user)
    db.commit()
    return {"ok": True}
