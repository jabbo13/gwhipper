"""The addresses for settings, apart from drives, appearance and the password."""

from typing import Annotated

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from gwhipper import settings
from gwhipper.api.views import Body
from gwhipper.database import Database
from gwhipper.library import names
from gwhipper.notify import Alerts, BadAddress
from gwhipper.rips.folders import FolderProblem, Folders


class AlertService(Body):
    address: Annotated[str, Field(min_length=1, max_length=2000)]


class Folder(BaseModel):
    path: str
    problem: FolderProblem | None
    free_bytes: int


class SettingsOut(BaseModel):
    ripping: settings.RipSettings
    alerts: settings.AlertSwitches
    alert_service: str | None  # only its name. The address stays secret
    hidden_introductions: list[settings.Introduction]
    dashboard: settings.Dashboard
    naming: settings.NamingSettings


class FoldersOut(BaseModel):
    library: Folder
    failed: Folder
    unknown: Folder


class PatternProblem(BaseModel):
    field: str
    problem: names.Problem


class NamesPreview(BaseModel):
    problem: PatternProblem | None = None
    examples: dict[str, str] = {}


def add_addresses(
    private: APIRouter, database: Database, folders: Folders, alerts: Alerts
) -> None:
    @private.get("/settings")
    def everything() -> SettingsOut:
        hidden = settings.load(database, settings.Introductions).hidden
        return SettingsOut(
            ripping=settings.load(database, settings.RipSettings),
            alerts=settings.load(database, settings.AlertSwitches),
            alert_service=alerts.service_name,
            hidden_introductions=sorted(hidden),
            dashboard=settings.load(database, settings.Dashboard),
            naming=settings.load(database, settings.NamingSettings),
        )

    @private.get("/folders")
    def folder_states() -> FoldersOut:
        found = {}
        for name in ("library", "failed", "unknown"):
            path = getattr(folders, name)
            problem, free = folders.check(path)
            found[name] = Folder(path=path.as_posix(), problem=problem, free_bytes=free)
        return FoldersOut(**found)

    @private.put("/settings/ripping", status_code=204)
    def ripping(body: settings.RipSettings) -> None:
        settings.save(database, body)

    @private.put("/settings/naming", status_code=204)
    def naming(body: settings.NamingSettings) -> None:
        if names.problem_with(body):
            raise HTTPException(422, "bad_pattern")
        settings.save(database, body)

    @private.post("/names/preview")
    def preview(body: settings.NamingSettings) -> NamesPreview:
        if found := names.problem_with(body):
            field, problem = found
            return NamesPreview(problem=PatternProblem(field=field, problem=problem))
        return NamesPreview(examples=names.examples(body))

    @private.put("/settings/alerts", status_code=204)
    def alert_switches(body: settings.AlertSwitches) -> None:
        settings.save(database, body)

    @private.put("/settings/introductions", status_code=204)
    def introductions(body: settings.Introductions) -> None:
        settings.save(database, body)

    @private.put("/settings/dashboard", status_code=204)
    def dashboard(body: settings.Dashboard) -> None:
        settings.save(database, body)

    @private.put("/alert-service", status_code=204)
    def connect(body: AlertService) -> None:
        try:
            alerts.connect(body.address)
        except BadAddress:
            raise HTTPException(422, "bad_address") from None

    @private.delete("/alert-service", status_code=204)
    def disconnect() -> None:
        alerts.disconnect()

    @private.post("/alert-service/test", status_code=204)
    async def test() -> None:
        sent = await alerts.send(
            "gwhipper test", "Alerts from gwhipper will look like this."
        )
        if not sent:
            raise HTTPException(502, "alert_not_sent")
