from foundation.backend.probe_policy import install_socket_guard


def pytest_sessionstart(session):
    install_socket_guard()
