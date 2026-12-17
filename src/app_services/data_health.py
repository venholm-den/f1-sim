from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from src.app_services.app_paths import resource_path


DATA_SOURCE_REQUIREMENTS = {
    "fantasy_prices": {
        "path_key": "fantasy_prices_path",
        "label": "Fantasy Prices",
        "required_columns": ["Driver"],
    },
    "track_profiles": {
        "path_key": "track_profiles_path",
        "label": "Track Profiles",
        "required_columns": ["Event", "OvertakingDifficulty"],
    },
    "fia_document_index": {
        "path_key": "fia_document_index_path",
        "label": "FIA Document Index",
        "required_columns": ["year", "event", "document_type"],
    },
    "team_power_units": {
        "path_key": "team_power_units_path",
        "label": "Team Power Units",
        "required_columns": ["Year", "Team", "PowerUnitSupplier"],
    },
}


@dataclass(frozen=True)
class DataSourceStatus:
    key: str
    label: str
    path: str
    exists: bool
    status: str
    row_count: int
    missing_columns: list[str]
    modified_at: str
    message: str


def _config_data_paths(config: dict[str, Any]) -> dict[str, str]:
    data = config.get("data", {})

    return {
        key: str(data.get(requirement["path_key"], ""))
        for key, requirement in DATA_SOURCE_REQUIREMENTS.items()
    }


def _fia_grid_health(frame: pd.DataFrame) -> tuple[str, str]:
    """CSV schema health does not prove the latest published grid was decoded."""
    from src.data_sources.fia_documents import FIA_DOCUMENT_COLUMNS
    from src.data_sources.fia_extraction import published_utc
    from src.data_sources.fia_asof import context_asof

    if frame.empty or not set(FIA_DOCUMENT_COLUMNS).issubset(frame):
        return 'valid', 'Ready'
    frame = frame.fillna('').copy()
    frame['year'] = pd.to_numeric(frame['year'],errors='coerce')
    now = pd.Timestamp.now(tz='UTC')
    stamps = pd.to_datetime(frame.published_at.map(published_utc),utc=True,errors='coerce')
    available = frame[stamps.le(now) & frame.year.notna()]
    if available.empty:
        return 'valid', 'Ready'
    latest = available.loc[stamps.loc[available.index].idxmax()]
    event = frame[frame.year.eq(latest.year) & frame.event.eq(latest.event)]
    grids = event[event.session.eq('R') & event.document_title.str.contains('starting grid',case=False,na=False)
                  & ~event.document_title.str.contains('sprint',case=False,na=False)]
    recalled = set(event.loc[event.status.eq('recalled'),'doc_number'])
    grids = grids[~grids.doc_number.isin(recalled)]
    if grids.empty:
        return 'valid', 'Ready'
    context = context_asof(frame,int(latest.year),latest.event,now)
    if context['official_grid'].empty:
        return 'warning', f'{latest.event}: published starting grid is awaiting verification.'
    return 'valid', f'{latest.event}: verified starting grid for {len(context["official_grid"])} drivers.'


def validate_data_sources(config: dict[str, Any]) -> list[DataSourceStatus]:
    paths = _config_data_paths(config)
    statuses: list[DataSourceStatus] = []

    for key, path_text in paths.items():
        requirement = DATA_SOURCE_REQUIREMENTS[key]
        file_path = resource_path(path_text) if path_text else Path(path_text)

        if not path_text or not file_path.exists():
            statuses.append(
                DataSourceStatus(
                    key=key,
                    label=str(requirement["label"]),
                    path=str(file_path) if path_text else path_text,
                    exists=False,
                    status="missing",
                    row_count=0,
                    missing_columns=list(requirement["required_columns"]),
                    modified_at="",
                    message="File is missing.",
                )
            )
            continue

        try:
            frame = pd.read_csv(file_path)
            required_columns = list(requirement["required_columns"])
            missing = [column for column in required_columns if column not in frame.columns]
            status = "valid" if not missing else "invalid"
            message = "Ready" if not missing else f"Missing columns: {', '.join(missing)}"
            if key == 'fia_document_index' and not missing:
                status, message = _fia_grid_health(frame)
        except Exception as exc:
            frame = pd.DataFrame()
            missing = list(requirement["required_columns"])
            status = "invalid"
            message = f"Could not read CSV: {exc}"

        modified_at = ""

        try:
            modified_at = pd.Timestamp(file_path.stat().st_mtime, unit="s").strftime(
                "%Y-%m-%d %H:%M"
            )
        except Exception:
            pass

        statuses.append(
            DataSourceStatus(
                key=key,
                label=str(requirement["label"]),
                path=str(file_path),
                exists=True,
                status=status,
                row_count=len(frame),
                missing_columns=missing,
                modified_at=modified_at,
                message=message,
            )
        )

    return statuses


def read_csv_preview(path: str | Path, max_rows: int = 50) -> pd.DataFrame:
    file_path = resource_path(path)

    if not file_path.exists():
        return pd.DataFrame()

    try:
        return pd.read_csv(file_path, nrows=max_rows)
    except Exception:
        return pd.DataFrame()
