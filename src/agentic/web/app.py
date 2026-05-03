"""Starlette app — multi-repo dashboard, spouštění runů, akce.

Routes:

* ``GET /`` — dashboard (formulář + historie runů přes všechna repa).
* ``GET /run?repo=<path>&id=<run_id>`` — detail runu.
* ``POST /new`` — spuštění nového runu (subprocess s ``--auto-approve``).
* ``POST /repos/add`` — registrace repa do ``~/.agentic/repos.json``.
* ``POST /repos/remove`` — unregister.
* ``POST /run/cancel`` — zabití běžícího subprocess.
* ``POST /run/delete`` — smazání run dir.
* ``GET /static/style.css`` — vestavěný CSS.

Server může běžet ve dvou módech:
* **single-repo** — uživatel pustil ``agentic --repo <X> web``; vidíme
  jen ten repo (registry se ignoruje).
* **multi-repo** — uživatel pustil ``agentic web`` bez ``--repo``;
  čteme registry ``~/.agentic/repos.json``.
"""

from __future__ import annotations

import json
from pathlib import Path

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.routing import Route

from agentic.config import RepoConfig, load_config
from agentic.registry import RegistryError, load_repos, register_repo, unregister_repo
from agentic.web import process, render
from agentic.web.runs import list_runs, load_run


def create_app(
    *,
    fixed_repo: Path | None = None,
    auto_refresh_seconds: int | None = 5,
) -> Starlette:
    """Postav Starlette app.

    Argumenty:
        fixed_repo: Pokud zadáno, server běží v single-repo módu — registry
            se ignoruje a UI ukazuje jen tento jeden repo. Pokud ``None``,
            čte se ``~/.agentic/repos.json``.
        auto_refresh_seconds: Auto-refresh detail page (v sekundách). Stránka
            se obnovuje jen když run aktivně běží (status=running).
    """

    def _active_repos() -> list[Path]:
        if fixed_repo is not None:
            return [fixed_repo]
        return load_repos()

    def _config_for(repo: Path) -> RepoConfig:
        return load_config(repo)

    async def index(_: Request) -> HTMLResponse:
        repos = _active_repos()
        grouped: list[tuple[Path, list, dict[str, str]]] = []
        for repo in repos:
            cfg = _config_for(repo)
            runs = list_runs(cfg)
            statuses: dict[str, str] = {}
            for run in runs:
                status = process.reconcile_status(run.root, run)
                if status is not None:
                    statuses[run.run_id] = status
            grouped.append((repo, runs, statuses))
        return HTMLResponse(
            render.render_dashboard(registered_repos=repos, grouped_runs=grouped)
        )

    async def run_detail(request: Request) -> HTMLResponse:
        repo_str = request.query_params.get("repo")
        run_id = request.query_params.get("id")
        if not repo_str or not run_id:
            return HTMLResponse(
                render.render_not_found("Chybí parametry repo nebo id."),
                status_code=400,
            )
        repo = Path(repo_str)
        cfg = _config_for(repo)
        run = load_run(cfg, run_id)
        if run is None:
            return HTMLResponse(
                render.render_not_found(f"Run {run_id} v {repo} nenalezen."),
                status_code=404,
            )
        web_status = process.reconcile_status(run.root, run)
        log_tail = process.tail_log(run.root)
        return HTMLResponse(
            render.render_run_detail(
                repo=repo,
                run=run,
                web_status=web_status,
                log_tail=log_tail,
                auto_refresh_seconds=auto_refresh_seconds,
            )
        )

    async def static_css(_: Request) -> Response:
        return Response(render.CSS, media_type="text/css")

    async def new_run(request: Request) -> Response:
        form = await request.form()
        repo_str = (form.get("repo") or "").strip()
        task = (form.get("task") or "").strip()
        max_iter_raw = (form.get("max_iterations") or "").strip()
        if not repo_str or not task:
            return HTMLResponse(
                render.render_error("Vyplň repo a zadání."),
                status_code=400,
            )
        repo = Path(repo_str)
        if not repo.exists():
            return HTMLResponse(
                render.render_error(f"Repo {repo} neexistuje."),
                status_code=400,
            )
        max_iter = None
        if max_iter_raw:
            try:
                max_iter = int(max_iter_raw)
            except ValueError:
                pass
        cfg = _config_for(repo)
        try:
            run_dir, _ = process.spawn_run(cfg, task, max_iterations=max_iter)
        except Exception as exc:  # noqa: BLE001
            return HTMLResponse(
                render.render_error(f"Nepodařilo se spustit run: {exc}"),
                status_code=500,
            )
        return RedirectResponse(
            f"/run?repo={repo}&id={run_dir.name}",
            status_code=303,
        )

    async def add_repo(request: Request) -> Response:
        form = await request.form()
        path = (form.get("path") or "").strip()
        if not path:
            return RedirectResponse("/", status_code=303)
        try:
            register_repo(path)
        except RegistryError as exc:
            return HTMLResponse(render.render_error(str(exc)), status_code=400)
        return RedirectResponse("/", status_code=303)

    async def remove_repo(request: Request) -> Response:
        form = await request.form()
        path = (form.get("repo") or "").strip()
        if path:
            unregister_repo(path)
        return RedirectResponse("/", status_code=303)

    async def continue_run(request: Request) -> Response:
        form = await request.form()
        repo_str = (form.get("repo") or "").strip()
        run_id = (form.get("id") or "").strip()
        if not repo_str or not run_id:
            return RedirectResponse("/", status_code=303)
        cfg = _config_for(Path(repo_str))
        run_dir = cfg.runs_dir / run_id
        if not run_dir.exists():
            return HTMLResponse(
                render.render_not_found(f"Run {run_id} nenalezen."),
                status_code=404,
            )
        if not (run_dir / "06_code_review.md").exists():
            return HTMLResponse(
                render.render_error(
                    f"Run {run_id} nemá 06_code_review.md — není z čeho iterovat."
                ),
                status_code=400,
            )
        try:
            process.spawn_continue(cfg, run_dir)
        except Exception as exc:  # noqa: BLE001
            return HTMLResponse(
                render.render_error(f"Nepodařilo se spustit continue: {exc}"),
                status_code=500,
            )
        return RedirectResponse(
            f"/run?repo={repo_str}&id={run_id}",
            status_code=303,
        )

    async def cancel_run(request: Request) -> Response:
        form = await request.form()
        repo_str = (form.get("repo") or "").strip()
        run_id = (form.get("id") or "").strip()
        if not repo_str or not run_id:
            return RedirectResponse("/", status_code=303)
        cfg = _config_for(Path(repo_str))
        run_dir = cfg.runs_dir / run_id
        if run_dir.exists():
            process.cancel_run(run_dir)
        return RedirectResponse(
            f"/run?repo={repo_str}&id={run_id}",
            status_code=303,
        )

    async def api_browse(request: Request) -> Response:
        """JSON endpoint pro folder browser — listuje podadresáře dané cesty.

        Bez ``path`` parametru vrátí domovský adresář uživatele. Skryté
        adresáře (začínající ``.``) se filtrují, vyjma ``.agentic`` (to
        je signal, že tam už agentic běží).
        """
        path_str = request.query_params.get("path") or str(Path.home())
        try:
            p = Path(path_str).expanduser().resolve()
        except (OSError, ValueError) as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        if not p.exists():
            return JSONResponse({"error": f"Cesta neexistuje: {p}"}, status_code=404)
        if not p.is_dir():
            return JSONResponse({"error": f"Není adresář: {p}"}, status_code=400)

        entries: list[dict] = []
        try:
            for entry in sorted(p.iterdir(), key=lambda e: e.name.lower()):
                if not entry.is_dir():
                    continue
                if entry.name.startswith(".") and entry.name != ".agentic":
                    continue
                try:
                    has_agentic = (entry / ".agentic").exists()
                except OSError:
                    has_agentic = False
                entries.append(
                    {
                        "name": entry.name,
                        "path": str(entry),
                        "has_agentic": has_agentic,
                    }
                )
        except PermissionError:
            return JSONResponse({"error": "Přístup odepřen"}, status_code=403)

        parent = str(p.parent) if p.parent != p else None
        return JSONResponse(
            {
                "path": str(p),
                "parent": parent,
                "entries": entries,
            }
        )

    async def api_mkdir(request: Request) -> Response:
        """POST /api/mkdir — vytvoří novou složku v zadaném parent adresáři.

        Form fields:
            path: Absolutní cesta k existujícímu parent adresáři.
            name: Jméno nové složky (bez path separatorů a tečkové notace).

        Vrací JSON ``{"path": "<abs_path_to_new_dir>"}`` při úspěchu, jinak
        chybu s vysvětlením.
        """
        form = await request.form()
        parent = (form.get("path") or "").strip()
        name = (form.get("name") or "").strip()
        if not parent or not name:
            return JSONResponse(
                {"error": "Vyplň parent path i name."}, status_code=400
            )
        if "/" in name or "\\" in name or name in (".", ".."):
            return JSONResponse(
                {"error": "Neplatný název složky (nesmí obsahovat / ani \\, ani být '.' / '..')."},
                status_code=400,
            )
        try:
            p = Path(parent).expanduser().resolve()
        except (OSError, ValueError) as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        if not p.exists() or not p.is_dir():
            return JSONResponse(
                {"error": f"Parent neexistuje nebo není adresář: {p}"},
                status_code=400,
            )
        new_dir = p / name
        if new_dir.exists():
            return JSONResponse(
                {"error": f"Složka už existuje: {new_dir}"}, status_code=409
            )
        try:
            new_dir.mkdir()
        except OSError as exc:
            return JSONResponse({"error": str(exc)}, status_code=500)
        return JSONResponse({"path": str(new_dir)})

    async def delete_run(request: Request) -> Response:
        form = await request.form()
        repo_str = (form.get("repo") or "").strip()
        run_id = (form.get("id") or "").strip()
        if not repo_str or not run_id:
            return RedirectResponse("/", status_code=303)
        cfg = _config_for(Path(repo_str))
        run_dir = cfg.runs_dir / run_id
        if run_dir.exists():
            process.delete_run(run_dir)
        return RedirectResponse("/", status_code=303)

    return Starlette(
        debug=False,
        routes=[
            Route("/", index, methods=["GET"]),
            Route("/run", run_detail, methods=["GET"]),
            Route("/new", new_run, methods=["POST"]),
            Route("/repos/add", add_repo, methods=["POST"]),
            Route("/repos/remove", remove_repo, methods=["POST"]),
            Route("/run/cancel", cancel_run, methods=["POST"]),
            Route("/run/delete", delete_run, methods=["POST"]),
            Route("/run/continue", continue_run, methods=["POST"]),
            Route("/api/browse", api_browse, methods=["GET"]),
            Route("/api/mkdir", api_mkdir, methods=["POST"]),
            Route("/static/style.css", static_css, methods=["GET"]),
        ],
    )
