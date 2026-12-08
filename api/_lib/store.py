# api/_lib/store.py — project/phase/update CRUD, budget utilisation and
# issue detection. Ported from app.py's sqlite3 helpers; the SQL and the
# rules are verbatim, only the transport changed: instead of pandas
# DataFrames it returns plain dicts/lists (JSON-ready), and it runs on the
# db.py backend (Turso or local SQLite) instead of a local grants.db.
from datetime import datetime


def _num(value, default=0.0):
    try:
        return float(value) if value is not None else default
    except (TypeError, ValueError):
        return default


def _int(value, default=0):
    try:
        return int(value) if value is not None else default
    except (TypeError, ValueError):
        return default


def add_project(db, title, abstract, researcher_name, institution,
                total_budget, start_date, end_date, predicted_acceptance):
    res = db.execute_write(
        "INSERT INTO projects (title, abstract, researcher_name, institution,"
        " total_budget, start_date, end_date, predicted_acceptance)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (title, abstract, str(researcher_name), str(institution),
         float(total_budget or 0), start_date, end_date,
         float(predicted_acceptance or 0)))
    return res["lastrowid"]


def add_project_phase(db, project_id, phase_name, allocated_budget,
                      start_date, end_date):
    res = db.execute_write(
        "INSERT INTO project_phases (project_id, phase_name, allocated_budget,"
        " start_date, end_date) VALUES (?, ?, ?, ?, ?)",
        (project_id, phase_name, float(allocated_budget or 0),
         start_date, end_date))
    return res["lastrowid"]


def add_project_update(db, project_id, phase_id, update_text,
                       progress_percentage, budget_used):
    db.execute_write(
        "INSERT INTO project_updates (project_id, phase_id, update_text,"
        " progress_percentage, budget_used) VALUES (?, ?, ?, ?, ?)",
        (project_id, phase_id, update_text, progress_percentage,
         float(budget_used or 0)))
    # Status transitions, verbatim from app.py.
    if progress_percentage >= 100:
        db.execute_write(
            "UPDATE projects SET status = 'completed' WHERE id = ?",
            (project_id,))
    elif progress_percentage > 0:
        db.execute_write(
            "UPDATE projects SET status = 'active' WHERE id = ?",
            (project_id,))


def get_projects(db):
    return db.execute("SELECT * FROM projects")


def get_project(db, project_id):
    rows = db.execute("SELECT * FROM projects WHERE id = ?", (project_id,))
    return rows[0] if rows else None


def get_project_phases(db, project_id):
    return db.execute(
        "SELECT * FROM project_phases WHERE project_id = ?", (project_id,))


def get_project_updates(db, project_id):
    return db.execute(
        "SELECT pu.*, pp.phase_name FROM project_updates pu"
        " JOIN project_phases pp ON pu.phase_id = pp.id"
        " WHERE pu.project_id = ? ORDER BY pu.update_date DESC",
        (project_id,))


def get_budget_utilization(db, project_id):
    rows = db.execute(
        "SELECT total_budget FROM projects WHERE id = ?", (project_id,))
    if not rows:
        return {'total_budget': 0, 'total_used': 0, 'remaining': 0,
                'utilization_percent': 0, 'by_phase': []}
    total_budget = _num(rows[0].get('total_budget'))

    used_rows = db.execute(
        "SELECT SUM(budget_used) AS total FROM project_updates"
        " WHERE project_id = ?", (project_id,))
    total_used = _num(used_rows[0].get('total') if used_rows else None)

    phases = db.execute(
        "SELECT pp.phase_name, pp.allocated_budget,"
        " COALESCE(SUM(pu.budget_used), 0) as used FROM project_phases pp"
        " LEFT JOIN project_updates pu ON pp.id = pu.phase_id"
        " WHERE pp.project_id = ? GROUP BY pp.id", (project_id,))
    by_phase = [{
        'phase_name': p.get('phase_name'),
        'allocated_budget': _num(p.get('allocated_budget')),
        'used': _num(p.get('used')),
    } for p in phases]

    utilization_percent = (total_used / total_budget * 100) if total_budget > 0 else 0
    return {
        'total_budget': total_budget,
        'total_used': total_used,
        'remaining': total_budget - total_used,
        'utilization_percent': utilization_percent,
        'by_phase': by_phase,
    }


def detect_project_issues(db, project_id):
    rows = db.execute(
        "SELECT start_date, end_date, status FROM projects WHERE id = ?",
        (project_id,))
    if not rows:
        return []
    project = rows[0]
    start_date, end_date, status = (
        project.get('start_date'), project.get('end_date'),
        project.get('status'))
    issues = []

    # Schedule rules — only when status is 'active', verbatim from app.py.
    if status == 'active':
        today = datetime.now().date()
        try:
            end_date_obj = datetime.strptime(end_date, "%Y-%m-%d").date()
            if today > end_date_obj:
                issues.append({'type': 'schedule', 'severity': 'high',
                               'message': 'Project is past its end date'})
            elif (end_date_obj - today).days < 30:
                issues.append({'type': 'schedule', 'severity': 'medium',
                               'message': 'Project is approaching its end date'})
        except Exception:
            pass

    budget_info = get_budget_utilization(db, project_id)
    if budget_info['utilization_percent'] > 100:
        issues.append({'type': 'budget', 'severity': 'high',
                       'message': f"Budget overused by {budget_info['utilization_percent'] - 100:.1f}%"})
    elif budget_info['utilization_percent'] > 90:
        issues.append({'type': 'budget', 'severity': 'medium',
                       'message': f"Budget utilization is high ({budget_info['utilization_percent']:.1f}%)"})

    last_rows = db.execute(
        "SELECT MAX(update_date) AS last_update FROM project_updates"
        " WHERE project_id = ?", (project_id,))
    last_update = last_rows[0].get('last_update') if last_rows else None
    if last_update:
        try:
            last_update_date = datetime.strptime(last_update, "%Y-%m-%d %H:%M:%S")
            days_since_update = (datetime.now() - last_update_date).days
            if days_since_update > 30:
                issues.append({'type': 'update', 'severity': 'medium',
                               'message': f'No updates in {days_since_update} days'})
        except Exception:
            pass

    return issues


def phase_budget_used(db, project_id, phase_id):
    """Total budget already used in one phase (caps the update form)."""
    updates = get_project_updates(db, project_id)
    return sum(_num(u.get('budget_used'))
               for u in updates if _int(u.get('phase_id')) == _int(phase_id))


def reports_summary(db):
    """Aggregations for the Reports page, verbatim from app.py."""
    projects = get_projects(db)
    total_budget = sum(_num(p.get('total_budget')) for p in projects)
    total_used = sum(
        get_budget_utilization(db, _int(p.get('id')))['total_used']
        for p in projects)
    status_counts = {}
    for p in projects:
        status_counts[p.get('status', 'unknown')] = \
            status_counts.get(p.get('status', 'unknown'), 0) + 1
    budget_by_project = []
    all_issues = []
    for p in projects:
        pid = _int(p.get('id'))
        info = get_budget_utilization(db, pid)
        budget_by_project.append({
            'project': p.get('title', 'Untitled'),
            'utilization_percent': info['utilization_percent'],
            'status': p.get('status', 'unknown'),
        })
        for issue in detect_project_issues(db, pid):
            all_issues.append({
                'project': p.get('title', 'Untitled'),
                'type': issue['type'],
                'severity': issue['severity'],
                'message': issue['message'],
            })
    issues_by_type = {}
    for issue in all_issues:
        issues_by_type[issue['type']] = issues_by_type.get(issue['type'], 0) + 1
    return {
        'total_projects': len(projects),
        'active_projects': sum(1 for p in projects if p.get('status') == 'active'),
        'completed_projects': sum(1 for p in projects if p.get('status') == 'completed'),
        'total_budget': total_budget,
        'total_used': total_used,
        'total_utilization_percent': (total_used / total_budget * 100) if total_budget > 0 else 0.0,
        'status_counts': status_counts,
        'budget_by_project': budget_by_project,
        'issues': all_issues,
        'issues_by_type': issues_by_type,
    }
