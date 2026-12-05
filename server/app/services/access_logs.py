"""Keep request method/path/status, never authentication query credentials."""
import logging


class PathOnlyAccessFilter(logging.Filter):
    def filter(self, record):
        if isinstance(record.args, tuple) and len(record.args) == 5:
            client, method, target, protocol, status = record.args
            if isinstance(target, str):
                record.args = (client, method, target.split('?', 1)[0], protocol, status)
        return True


def install_access_filter():
    logger = logging.getLogger('uvicorn.access')
    if not any(isinstance(item, PathOnlyAccessFilter) for item in logger.filters):
        logger.addFilter(PathOnlyAccessFilter())
