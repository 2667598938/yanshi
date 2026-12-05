import logging
from app.services.access_logs import PathOnlyAccessFilter, install_access_filter


def test_access_logs_retain_method_path_status_without_query_credentials():
    record=logging.LogRecord('uvicorn.access',logging.INFO,'',1,'%s - "%s %s HTTP/%s" %d',
        ('127.0.0.1','GET','/api/v1/auth/oauth/google/callback?code=synthetic-private-code&state=synthetic-state','1.1',303),None)
    assert PathOnlyAccessFilter().filter(record)
    text=record.getMessage()
    assert 'GET /api/v1/auth/oauth/google/callback HTTP/1.1' in text and '303' in text
    assert 'synthetic-private-code' not in text and 'synthetic-state' not in text
    record.args=('127.0.0.1','GET','/login?oauth_ticket=synthetic-private-ticket','1.1',200)
    PathOnlyAccessFilter().filter(record)
    assert 'synthetic-private-ticket' not in record.getMessage()


def test_access_filter_installation_is_idempotent_and_does_not_break_other_records():
    install_access_filter();install_access_filter()
    assert sum(isinstance(item,PathOnlyAccessFilter) for item in logging.getLogger('uvicorn.access').filters)==1
    record=logging.LogRecord('uvicorn.access',logging.INFO,'',1,'ready',(),None)
    assert PathOnlyAccessFilter().filter(record) and record.getMessage()=='ready'
