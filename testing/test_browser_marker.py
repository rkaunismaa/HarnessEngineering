def test_browser_marker_registered(pytestconfig):
    markers = "\n".join(pytestconfig.getini("markers"))
    assert "browser:" in markers
