"""Shared v1 report contract. Canonical schema lives in wuwa-scripts/schemas."""
from datetime import datetime, timezone
import re

REPORT_TYPES = {'monitor-analysis', 'asset-audit', 'upstream-sync'}
SCOPES = {'bundled', 'peIcons', 'publicAtlas', 'cdnContent'}
STATUSES = {'checked', 'partial', 'skipped', 'failed'}


def validate_report(report, expected_type=None, allow_legacy=True):
    if not isinstance(report, dict):
        raise ValueError('Report must be an object')
    if 'schemaVersion' not in report:
        if not allow_legacy or not isinstance(report.get('version'), str):
            raise ValueError('Missing schemaVersion or legacy version')
        return report
    if type(report['schemaVersion']) is not int or report['schemaVersion'] != 1:
        raise ValueError('Unsupported report schemaVersion')
    if report.get('reportType') not in REPORT_TYPES:
        raise ValueError('Invalid reportType')
    if expected_type and report['reportType'] != expected_type:
        raise ValueError('Unexpected reportType')
    if not re.fullmatch(r'\d+\.\d+\.\d+', report.get('version', '')):
        raise ValueError('Invalid report version')
    try:
        timestamp = datetime.fromisoformat(report['generatedAt'].replace('Z', '+00:00'))
        if timestamp.tzinfo is None:
            raise ValueError('Timestamp must include timezone')
    except (KeyError, AttributeError, TypeError, ValueError) as error:
        raise ValueError('Invalid generatedAt timestamp') from error
    source = report.get('source', {})
    if not isinstance(source, dict) or source.get('kind') not in {'installer', 'executable', 'frontend'}:
        raise ValueError('Invalid sample kind')
    if not isinstance(source.get('location'), str) or not source['location'].strip():
        raise ValueError('Missing sample location')
    for key in ['installerSha256', 'mainExeSha256']:
        if key not in source or (source[key] is not None and not re.fullmatch(r'[0-9a-f]{64}', str(source[key]))):
            raise ValueError('Invalid sample hash: ' + key)
        if key in report and report[key] != source[key]:
            raise ValueError('Conflicting sample hash: ' + key)
    if source['kind'] == 'installer' and source['installerSha256'] is None:
        raise ValueError('Installer sample requires installer hash')
    if source['kind'] == 'executable' and (source['mainExeSha256'] is None or source['installerSha256'] is not None):
        raise ValueError('Executable sample requires only main EXE hash')
    if report.get('mainExe') and report['mainExe'].get('sha256') != source['mainExeSha256']:
        raise ValueError('Main EXE evidence differs from source')
    if report.get('manifest') and report['manifest'].get('sourceSha256') != source['mainExeSha256']:
        raise ValueError('Recovery evidence differs from source')
    coverage = report.get('coverage', {})
    if not isinstance(coverage, dict) or not SCOPES.issubset(coverage) or any(coverage[k] not in STATUSES for k in SCOPES):
        raise ValueError('Invalid or incomplete coverage')
    return report


def version_report(payload, report_type, source, coverage):
    report = dict(payload, schemaVersion=1, reportType=report_type,
                  generatedAt=datetime.now(timezone.utc).isoformat(), source=source, coverage=coverage)
    return validate_report(report, report_type, allow_legacy=False)
