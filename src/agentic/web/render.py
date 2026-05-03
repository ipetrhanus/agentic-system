"""Render helpers — markdown → HTML, layout fragmenty.

Přímý markdown-it bez Jinja2 (úmyslně malá závislost). HTML se sestavuje
přes f-strings; obsah z markdownu je sanitizován markdown-it (defaultně
escaped raw HTML).
"""

from __future__ import annotations

import html
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from markdown_it import MarkdownIt

from agentic.web.runs import RunInfo


_MD = MarkdownIt("commonmark").enable("table").enable("strikethrough")


def md_to_html(text: str) -> str:
    """Konvertuj markdown na sanitizované HTML."""
    return _MD.render(text)


def page(title: str, body: str, extra_head: str = "") -> str:
    """Layout obal — společné <head>, <body>, navigace + folder browser."""
    return (
        "<!DOCTYPE html>\n"
        '<html lang="cs"><head>'
        '<meta charset="utf-8">'
        f"<title>{html.escape(title)} — Agentic</title>"
        '<link rel="stylesheet" href="/static/style.css">'
        f"{extra_head}"
        "</head><body>"
        '<header class="topbar">'
        '<a class="brand" href="/">Agentic</a>'
        '<span class="sep">·</span>'
        f'<span class="title">{html.escape(title)}</span>'
        "</header>"
        f'<main class="container">{body}</main>'
        f"{_FOLDER_BROWSER_MODAL}"
        f"{_FOLDER_BROWSER_JS}"
        "</body></html>"
    )


def _fmt_dt(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def _q(repo: Path) -> str:
    """URL-encoded path pro query string."""
    return quote(str(repo), safe="")


def status_badge(status: str) -> str:
    """HTML span pro status (running/done/failed/cancelled/unknown)."""
    cls = {
        "running": "badge running",
        "done": "badge done",
        "failed": "badge failed",
        "cancelled": "badge cancelled",
    }.get(status, "badge")
    return f'<span class="{cls}">{html.escape(status)}</span>'


def render_dashboard(
    *,
    registered_repos: list[Path],
    grouped_runs: list[tuple[Path, list[RunInfo], dict[str, str]]],
) -> str:
    """Render hlavní stránky.

    Argumenty:
        registered_repos: Seznam cest pro dropdown (z registry).
        grouped_runs: Seznam ``(repo_path, [RunInfo], {run_id: web_status})``
            — runy pro každé sledované repo + jejich web_status (pokud má
            ``.web_run.json``).
    """
    if not registered_repos:
        repo_section = (
            '<section class="card">'
            "<h2>Zaregistruj první target repo</h2>"
            '<p class="muted">Web UI prohlíží runy v jednom nebo více target repech. '
            "Začni přidáním cesty:</p>"
            f"{_render_add_repo_form()}"
            "</section>"
        )
    else:
        repo_section = (
            '<section class="card">'
            "<h2>Spustit nový run</h2>"
            f"{_render_new_run_form(registered_repos)}"
            "</section>"
            '<section class="card">'
            "<h2>Sledovaná target repa</h2>"
            f"{_render_repo_list(registered_repos)}"
            f"{_render_add_repo_form()}"
            "</section>"
        )

    runs_section = '<section class="card"><h2>Historie runů</h2>'
    if not grouped_runs or all(not runs for _, runs, _ in grouped_runs):
        runs_section += '<p class="muted">Zatím žádné runy.</p>'
    else:
        for repo, runs, statuses in grouped_runs:
            if not runs:
                continue
            runs_section += f'<h3 class="repo-heading"><code>{html.escape(str(repo))}</code></h3>'
            runs_section += _render_runs_table(repo, runs, statuses)
    runs_section += "</section>"

    body = f"{repo_section}{runs_section}"
    return page("Dashboard", body)


def _render_new_run_form(registered_repos: list[Path]) -> str:
    options = "".join(
        f'<option value="{html.escape(str(p))}">{html.escape(str(p))}</option>'
        for p in registered_repos
    )
    return (
        '<form method="post" action="/new" class="form">'
        '<label>Target repo<br>'
        f'<select name="repo" required>{options}</select>'
        "</label>"
        '<label>Zadání<br>'
        '<textarea name="task" rows="6" required '
        'placeholder="Např. Postav jednoduchou TODO appku v C# a Reactu s JWT autentizací."></textarea>'
        "</label>"
        '<label>Max iterací autor↔kritik (volitelné, default 2)<br>'
        '<input type="number" name="max_iterations" min="1" max="5" placeholder="2">'
        "</label>"
        '<p class="muted small">'
        "⚠ Web mode běží s <code>--auto-approve</code> — workflow nezastavuje na "
        "checkpointech a doběhne až na konec. Pokud chceš HITL kontrolu, použij CLI."
        "</p>"
        '<button type="submit" class="primary">Spustit run</button>'
        "</form>"
    )


def _render_repo_list(repos: list[Path]) -> str:
    items: list[str] = []
    for repo in repos:
        items.append(
            "<li>"
            f"<code>{html.escape(str(repo))}</code> "
            '<form method="post" action="/repos/remove" class="inline">'
            f'<input type="hidden" name="repo" value="{html.escape(str(repo))}">'
            '<button type="submit" class="link-button">odebrat</button>'
            "</form>"
            "</li>"
        )
    return f'<ul class="repo-list">{"".join(items)}</ul>'


def _render_add_repo_form() -> str:
    return (
        '<form method="post" action="/repos/add" class="form-inline">'
        '<input type="text" id="add-repo-path" name="path" '
        'placeholder="/cesta/k/target/repu" required>'
        '<button type="button" class="secondary" '
        "onclick=\"openFolderBrowser('add-repo-path')\">Procházet…</button>"
        '<button type="submit">+ Přidat repo</button>'
        "</form>"
    )


def _render_runs_table(
    repo: Path, runs: list[RunInfo], statuses: dict[str, str]
) -> str:
    rows: list[str] = []
    for run in runs:
        web_status = statuses.get(run.run_id, "")
        badge = status_badge(web_status) if web_status else status_badge("done")
        run_url = f"/run?repo={_q(repo)}&id={quote(run.run_id)}"
        cancel_form = ""
        if web_status == "running":
            cancel_form = (
                f'<form method="post" action="/run/cancel" class="inline">'
                f'<input type="hidden" name="repo" value="{html.escape(str(repo))}">'
                f'<input type="hidden" name="id" value="{html.escape(run.run_id)}">'
                '<button type="submit" class="link-button danger">zrušit</button>'
                "</form>"
            )
        delete_form = (
            f'<form method="post" action="/run/delete" class="inline" '
            'onsubmit="return confirm(\'Opravdu smazat tento run?\');">'
            f'<input type="hidden" name="repo" value="{html.escape(str(repo))}">'
            f'<input type="hidden" name="id" value="{html.escape(run.run_id)}">'
            '<button type="submit" class="link-button danger">smazat</button>'
            "</form>"
        )
        rows.append(
            "<tr>"
            f'<td><a href="{run_url}">{html.escape(run.run_id)}</a></td>'
            f'<td class="muted">{_fmt_dt(run.created_at)}</td>'
            f"<td>{badge}</td>"
            f"<td>{len(run.artifacts)}</td>"
            f'<td class="excerpt">{html.escape(run.task_excerpt)}</td>'
            f'<td class="actions">{cancel_form} {delete_form}</td>'
            "</tr>"
        )
    return (
        '<table class="runs">'
        "<thead><tr>"
        "<th>Run ID</th><th>Vytvořeno</th><th>Status</th>"
        "<th>Artef.</th><th>Zadání</th><th>Akce</th>"
        "</tr></thead>"
        f'<tbody>{"".join(rows)}</tbody>'
        "</table>"
    )


def render_run_detail(
    *,
    repo: Path,
    run: RunInfo,
    web_status: str | None = None,
    log_tail: str = "",
    auto_refresh_seconds: int | None = None,
) -> str:
    """Render detailu runu — všechny artefakty + task + status + log tail."""
    extra_head = ""
    if auto_refresh_seconds is not None and web_status == "running":
        # Auto-refresh jen pokud aktivně běží — pro hotové runy je zbytečný.
        extra_head = f'<meta http-equiv="refresh" content="{auto_refresh_seconds}">'

    task_text = (run.root / "task.txt").read_text(encoding="utf-8")
    task_html = md_to_html(f"```\n{task_text}\n```")
    sections: list[str] = [
        '<section class="artifact">'
        '<h2 class="art-title" id="task">Zadání (task.txt)</h2>'
        f'<div class="art-meta muted">vytvořeno {_fmt_dt(run.created_at)}</div>'
        f'<div class="art-body">{task_html}</div>'
        "</section>"
    ]

    for artifact in run.artifacts:
        text = artifact.path.read_text(encoding="utf-8")
        body_html = md_to_html(text)
        sections.append(
            '<section class="artifact">'
            f'<h2 class="art-title" id="{html.escape(artifact.name)}">{html.escape(artifact.label)}</h2>'
            f'<div class="art-meta muted">'
            f"{html.escape(artifact.name)} · {artifact.size_human} · "
            f"poslední změna {_fmt_dt(artifact.mtime)}"
            "</div>"
            f'<div class="art-body">{body_html}</div>'
            "</section>"
        )

    log_section = ""
    if log_tail:
        log_section = (
            '<section class="card log-section">'
            "<h2>Log běhu (posledních 30 řádek)</h2>"
            f'<pre class="log">{html.escape(log_tail)}</pre>'
            "</section>"
        )

    toc_items = ['<li><a href="#task">Zadání</a></li>']
    for artifact in run.artifacts:
        toc_items.append(
            f'<li><a href="#{html.escape(artifact.name)}">{html.escape(artifact.label)}</a></li>'
        )
    toc = f'<nav class="toc"><ol>{"".join(toc_items)}</ol></nav>'

    badge = status_badge(web_status) if web_status else status_badge("done")
    cancel_btn = ""
    if web_status == "running":
        cancel_btn = (
            f'<form method="post" action="/run/cancel" class="inline">'
            f'<input type="hidden" name="repo" value="{html.escape(str(repo))}">'
            f'<input type="hidden" name="id" value="{html.escape(run.run_id)}">'
            '<button type="submit" class="danger">Zrušit běh</button>'
            "</form>"
        )

    # "Iterovat" tlačítko — když existuje 06_code_review.md a run právě neběží.
    iterate_btn = ""
    has_review = (run.root / "06_code_review.md").exists()
    if has_review and web_status != "running":
        iterate_btn = (
            f'<form method="post" action="/run/continue" class="inline">'
            f'<input type="hidden" name="repo" value="{html.escape(str(repo))}">'
            f'<input type="hidden" name="id" value="{html.escape(run.run_id)}">'
            '<button type="submit" class="primary big">'
            "🔁 Iterovat — opravit dle review"
            "</button>"
            '<span class="muted small" style="margin-left:12px;">'
            "Implementeři přečtou 06_code_review.md a opraví blockery/majors v "
            "<code>proposed_changes/</code>."
            "</span>"
            "</form>"
        )

    body = (
        f'<p><a href="/">← zpět na dashboard</a></p>'
        f"<h1>Run <code>{html.escape(run.run_id)}</code> {badge}</h1>"
        f'<p class="muted">'
        f"<code>{html.escape(str(repo))}</code> · "
        f"vytvořeno {_fmt_dt(run.created_at)} · "
        f"{len(run.artifacts)} artefaktů"
        f"</p>"
        f"{cancel_btn}"
        f"{iterate_btn}"
        f"{log_section}"
        f"{toc}"
        f'<div class="artifacts">{"".join(sections)}</div>'
    )
    return page(f"Run {run.run_id}", body, extra_head=extra_head)


def render_not_found(message: str) -> str:
    body = (
        f"<h1>Nenalezeno</h1>"
        f'<p class="muted">{html.escape(message)}</p>'
        '<p><a href="/">← zpět na dashboard</a></p>'
    )
    return page("Not Found", body)


def render_error(message: str) -> str:
    body = (
        '<h1>Chyba</h1>'
        f'<p class="error">{html.escape(message)}</p>'
        '<p><a href="/">← zpět na dashboard</a></p>'
    )
    return page("Error", body)


_FOLDER_BROWSER_MODAL = """\
<div id="fb-modal" class="modal" hidden>
  <div class="modal-content">
    <div class="modal-header">
      <h3>Vyber složku</h3>
      <button type="button" class="link-button" onclick="closeFolderBrowser()">✕</button>
    </div>
    <div id="fb-current" class="fb-current muted"></div>
    <div class="fb-toolbar">
      <button type="button" class="secondary" onclick="toggleNewFolderInput()">+ Nová složka</button>
    </div>
    <form id="fb-newfolder" class="fb-newfolder" hidden onsubmit="createNewFolder(event)">
      <input type="text" id="fb-newfolder-name" placeholder="název nové složky" required>
      <button type="submit" class="primary">Vytvořit</button>
      <button type="button" onclick="toggleNewFolderInput()">Zrušit</button>
    </form>
    <ul id="fb-list" class="fb-list"></ul>
    <div id="fb-error" class="error" hidden></div>
    <div class="modal-actions">
      <button type="button" onclick="closeFolderBrowser()">Zrušit</button>
      <button type="button" class="primary" id="fb-select-btn"
              onclick="selectCurrentFolder()">Vybrat tuto složku</button>
    </div>
  </div>
</div>
"""

_FOLDER_BROWSER_JS = """\
<script>
(function() {
  let fbCurrentPath = null;
  let fbTargetInputId = null;

  window.openFolderBrowser = function(targetInputId) {
    fbTargetInputId = targetInputId;
    document.getElementById('fb-modal').hidden = false;
    const startPath = document.getElementById(targetInputId).value.trim() || '';
    loadFolder(startPath);
  };

  window.closeFolderBrowser = function() {
    document.getElementById('fb-modal').hidden = true;
  };

  window.selectCurrentFolder = function() {
    if (!fbCurrentPath || !fbTargetInputId) return;
    document.getElementById(fbTargetInputId).value = fbCurrentPath;
    closeFolderBrowser();
  };

  window.toggleNewFolderInput = function() {
    const f = document.getElementById('fb-newfolder');
    f.hidden = !f.hidden;
    if (!f.hidden) {
      const inp = document.getElementById('fb-newfolder-name');
      inp.value = '';
      inp.focus();
    }
  };

  window.createNewFolder = async function(e) {
    e.preventDefault();
    const name = document.getElementById('fb-newfolder-name').value.trim();
    if (!name || !fbCurrentPath) return;
    const fd = new FormData();
    fd.append('path', fbCurrentPath);
    fd.append('name', name);
    let resp;
    try {
      resp = await fetch('/api/mkdir', { method: 'POST', body: fd });
    } catch (err) {
      showFbError('Chyba sítě: ' + err.message);
      return;
    }
    const data = await resp.json();
    if (!resp.ok) {
      showFbError(data.error || ('HTTP ' + resp.status));
      return;
    }
    document.getElementById('fb-newfolder').hidden = true;
    // Reload aktuální složky a navigace dovnitř nově vytvořené.
    loadFolder(data.path);
  };

  function showFbError(msg) {
    const errEl = document.getElementById('fb-error');
    errEl.textContent = msg;
    errEl.hidden = false;
  }

  async function loadFolder(path) {
    const errEl = document.getElementById('fb-error');
    errEl.hidden = true;
    errEl.textContent = '';
    const url = '/api/browse' + (path ? '?path=' + encodeURIComponent(path) : '');
    let resp;
    try {
      resp = await fetch(url);
    } catch (e) {
      errEl.textContent = 'Chyba sítě: ' + e.message;
      errEl.hidden = false;
      return;
    }
    const data = await resp.json();
    if (!resp.ok) {
      errEl.textContent = data.error || ('HTTP ' + resp.status);
      errEl.hidden = false;
      return;
    }
    fbCurrentPath = data.path;
    document.getElementById('fb-current').textContent = data.path;

    const list = document.getElementById('fb-list');
    list.innerHTML = '';

    if (data.parent !== null) {
      list.appendChild(makeRow('📁 ..', data.parent, false));
    }
    if (data.entries.length === 0 && data.parent === null) {
      const li = document.createElement('li');
      li.className = 'fb-empty';
      li.textContent = '(prázdné)';
      list.appendChild(li);
    }
    for (const entry of data.entries) {
      const icon = entry.has_agentic ? '⚙️ ' : '📁 ';
      list.appendChild(makeRow(icon + entry.name, entry.path, entry.has_agentic));
    }
  }

  function makeRow(label, path, highlight) {
    const li = document.createElement('li');
    if (highlight) li.classList.add('has-agentic');
    const a = document.createElement('a');
    a.href = '#';
    a.textContent = label;
    a.addEventListener('click', (e) => {
      e.preventDefault();
      loadFolder(path);
    });
    li.appendChild(a);
    return li;
  }
})();
</script>
"""

CSS = """\
:root {
  --fg: #1a1a1a;
  --muted: #6b6b6b;
  --bg: #fafafa;
  --bg-elev: #ffffff;
  --border: #e3e3e3;
  --accent: #2563eb;
  --accent-hover: #1d4ed8;
  --code-bg: #f3f3f3;
  --danger: #dc2626;
  --success: #16a34a;
  --warning: #f59e0b;
  --info: #0891b2;
}
* { box-sizing: border-box; }
body { margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, sans-serif; color: var(--fg); background: var(--bg); line-height: 1.5; }

/* Globální reset pro tlačítka — vypneme nativní -webkit-appearance,
   která na macOS Safari/Chrome přepisuje pozadí a barvu textu, čímž
   se ztrácí kontrast. Naše třídy si pak řídí styl samy. */
button { appearance: none; -webkit-appearance: none; font-family: inherit; font-size: inherit; line-height: 1.4; color: var(--fg); background: var(--bg); border: 1px solid var(--border); border-radius: 5px; padding: 8px 14px; cursor: pointer; }
button:hover { background: var(--code-bg); }
button[disabled] { opacity: 0.5; cursor: not-allowed; }
.topbar { background: var(--bg-elev); padding: 12px 24px; border-bottom: 1px solid var(--border); display: flex; align-items: center; gap: 8px; }
.brand { font-weight: 700; color: var(--accent); text-decoration: none; }
.sep { color: var(--muted); }
.title { color: var(--muted); }
.container { max-width: 1100px; margin: 24px auto; padding: 0 24px; }
.muted { color: var(--muted); }
.muted.small { font-size: 0.85em; }
.error { color: var(--danger); }
a { color: var(--accent); text-decoration: none; }
a:hover { text-decoration: underline; }
code, pre { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }
code { background: var(--code-bg); padding: 1px 5px; border-radius: 3px; font-size: 0.9em; }
pre { background: var(--code-bg); padding: 12px; border-radius: 6px; overflow-x: auto; }
pre code { background: transparent; padding: 0; }

/* Cards */
.card { background: var(--bg-elev); border: 1px solid var(--border); border-radius: 8px; padding: 20px 24px; margin-bottom: 20px; }
.card h2 { margin-top: 0; }
.repo-heading { margin-top: 24px; font-size: 1em; color: var(--muted); font-weight: 500; }

/* Forms */
.form { display: flex; flex-direction: column; gap: 12px; }
.form label { display: flex; flex-direction: column; gap: 4px; font-weight: 500; }
.form input, .form select, .form textarea, .form-inline input { padding: 8px 10px; border: 1px solid var(--border); border-radius: 5px; font-size: 0.95em; font-family: inherit; }
.form textarea { font-family: inherit; resize: vertical; }
.form button.primary { background: var(--accent); color: white; border: none; padding: 10px 20px; border-radius: 5px; font-size: 1em; cursor: pointer; align-self: flex-start; }
.form button.primary:hover { background: var(--accent-hover); }
.form-inline { display: flex; gap: 8px; margin-top: 12px; }
.form-inline input { flex: 1; }
.form-inline button { background: var(--accent); color: white; border: none; padding: 8px 14px; border-radius: 5px; cursor: pointer; }
form.inline { display: inline; margin: 0; padding: 0; }
.link-button { background: transparent !important; border: none !important; color: var(--accent); cursor: pointer; padding: 2px 4px; font-size: inherit; font-family: inherit; text-decoration: underline; border-radius: 3px; }
.link-button:hover { background: var(--code-bg) !important; }
.link-button.danger { color: var(--danger); }
.link-button.danger:hover { background: #fee2e2 !important; }
button.danger { background: var(--danger) !important; color: white !important; border: 1px solid var(--danger) !important; padding: 8px 14px; border-radius: 5px; cursor: pointer; }
button.danger:hover { background: #b91c1c !important; }

/* Repo list */
.repo-list { list-style: none; padding: 0; }
.repo-list li { padding: 6px 0; border-bottom: 1px solid var(--border); display: flex; justify-content: space-between; align-items: center; }
.repo-list li:last-child { border-bottom: none; }

/* Tables */
table.runs { width: 100%; border-collapse: collapse; }
table.runs th, table.runs td { text-align: left; padding: 8px 10px; border-bottom: 1px solid var(--border); }
table.runs th { background: #f6f6f6; font-weight: 600; font-size: 0.85em; }
table.runs td.excerpt { max-width: 300px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
table.runs td.actions { white-space: nowrap; }

/* Badges */
.badge { display: inline-block; padding: 2px 8px; border-radius: 4px; font-size: 0.85em; font-weight: 500; }
.badge.running { background: #dbeafe; color: var(--accent); animation: pulse 2s infinite; }
.badge.done { background: #d1fae5; color: var(--success); }
.badge.failed { background: #fee2e2; color: var(--danger); }
.badge.cancelled { background: #fef3c7; color: var(--warning); }
@keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.6; } }

/* Detail */
.toc { background: var(--bg-elev); border: 1px solid var(--border); border-radius: 6px; padding: 12px 24px; margin-bottom: 24px; }
.toc ol { margin: 4px 0; }
.toc a { color: var(--fg); }
.artifact { background: var(--bg-elev); border: 1px solid var(--border); border-radius: 6px; padding: 24px; margin-bottom: 20px; }
.art-title { margin-top: 0; font-size: 1.4em; }
.art-meta { font-size: 0.85em; margin-bottom: 16px; }
.art-body table { border-collapse: collapse; margin: 12px 0; }
.art-body table th, .art-body table td { border: 1px solid var(--border); padding: 6px 10px; text-align: left; }
.art-body table th { background: #f6f6f6; }
.art-body blockquote { border-left: 3px solid var(--border); margin: 12px 0; padding: 4px 16px; color: var(--muted); }
h1, h2, h3, h4 { line-height: 1.25; }
h1 { font-size: 1.8em; }

/* Iterate button — bigger CTA */
button.primary.big { padding: 12px 24px; font-size: 1.05em; background: var(--accent); color: white; border: none; border-radius: 6px; cursor: pointer; margin: 16px 0; box-shadow: 0 2px 6px rgba(37,99,235,0.2); }
button.primary.big:hover { background: var(--accent-hover); transform: translateY(-1px); box-shadow: 0 4px 10px rgba(37,99,235,0.3); }

/* Log section */
.log-section { background: #1a1a1a; color: #e5e5e5; border-color: #1a1a1a; }
.log-section h2 { color: #e5e5e5; }
.log-section .log { background: #0d0d0d; color: #d4d4d4; border-radius: 4px; max-height: 360px; overflow-y: auto; font-size: 0.85em; }

/* Form-inline tweaks pro folder browser button */
.form-inline button.secondary { background: var(--bg); color: var(--fg); border: 1px solid var(--border); padding: 8px 12px; border-radius: 5px; cursor: pointer; }
.form-inline button.secondary:hover { background: var(--code-bg); }

/* Folder browser modal */
.modal { position: fixed; inset: 0; background: rgba(0,0,0,0.4); display: flex; align-items: center; justify-content: center; z-index: 100; }
.modal[hidden] { display: none; }
.modal-content { background: var(--bg-elev); border-radius: 8px; padding: 20px; min-width: 480px; max-width: 90vw; max-height: 85vh; overflow: hidden; display: flex; flex-direction: column; box-shadow: 0 10px 40px rgba(0,0,0,0.2); }
.modal-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }
.modal-header h3 { margin: 0; }
.fb-current { font-family: ui-monospace, monospace; padding: 8px 12px; background: var(--code-bg); border-radius: 5px; margin-bottom: 12px; font-size: 0.9em; word-break: break-all; }
.fb-list { list-style: none; margin: 0; padding: 0; overflow-y: auto; flex: 1; min-height: 280px; max-height: 50vh; border: 1px solid var(--border); border-radius: 5px; }
.fb-list li { border-bottom: 1px solid var(--border); }
.fb-list li:last-child { border-bottom: none; }
.fb-list li a { display: block; padding: 8px 14px; color: var(--fg); }
.fb-list li a:hover { background: var(--code-bg); text-decoration: none; }
.fb-list li.has-agentic a { font-weight: 600; color: var(--accent); }
.fb-list li.fb-empty { padding: 14px; color: var(--muted); text-align: center; }
.modal-actions { display: flex; justify-content: flex-end; gap: 8px; margin-top: 14px; }
.modal-actions button { padding: 8px 16px; border-radius: 5px; cursor: pointer; border: 1px solid var(--border); background: var(--bg); color: var(--fg); }
.modal-actions button.primary { background: var(--accent); color: white; border-color: var(--accent); }
.modal-actions button.primary:hover { background: var(--accent-hover); }

/* Folder browser: nová složka */
.fb-toolbar { margin-bottom: 8px; display: flex; gap: 8px; }
.fb-toolbar button.secondary { background: var(--bg); color: var(--fg); border: 1px solid var(--border); padding: 6px 12px; border-radius: 5px; cursor: pointer; font-size: 0.9em; }
.fb-toolbar button.secondary:hover { background: var(--code-bg); }
.fb-newfolder { display: flex; gap: 8px; margin-bottom: 10px; padding: 10px; background: var(--code-bg); border-radius: 5px; }
.fb-newfolder[hidden] { display: none; }
.fb-newfolder input { flex: 1; padding: 6px 10px; border: 1px solid var(--border); border-radius: 4px; }
.fb-newfolder button { padding: 6px 12px; border-radius: 4px; cursor: pointer; border: 1px solid var(--border); background: var(--bg); color: var(--fg); }
.fb-newfolder button.primary { background: var(--accent); color: white; border-color: var(--accent); }
"""
