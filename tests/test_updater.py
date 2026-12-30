from winloadxray.platform.updater import parse_version, pick_asset

RELEASE = {
    "tag_name": "v2.1.0",
    "assets": [
        {"name": "winLoadXRAY.exe", "browser_download_url": "https://dl/win.exe"},
        {"name": "winLoadXRAY-win7.exe", "browser_download_url": "https://dl/win7.exe"},
        {"name": "winLoadXRAY-linux-x64.tar.gz", "browser_download_url": "https://dl/linux.tar.gz"},
        {"name": "checksums.txt", "browser_download_url": "https://dl/sums"},
    ],
}


def test_parse_version_ordering():
    assert parse_version("v2.0.0") == (2, 0, 0)
    assert parse_version("v1.39-beta") > parse_version("v1.5")
    assert parse_version("v2.0.0") > parse_version("v1.39-beta")
    assert parse_version("garbage") == (0,)


def test_pick_asset_windows():
    version, url = pick_asset(RELEASE, win7=False, linux=False)
    assert (version, url) == ("v2.1.0", "https://dl/win.exe")


def test_pick_asset_win7():
    assert pick_asset(RELEASE, win7=True)[1] == "https://dl/win7.exe"


def test_pick_asset_linux():
    assert pick_asset(RELEASE, linux=True)[1] == "https://dl/linux.tar.gz"


def test_pick_asset_fallbacks():
    assert pick_asset({"tag_name": "v1", "assets": []}) == ("v1", None)
    # нет linux-ассета — None
    only_win = {"tag_name": "v9", "assets": [{"name": "winLoadXRAY.exe", "browser_download_url": "u"}]}
    assert pick_asset(only_win, linux=True) == ("v9", None)
    # только win7-ассет — для обычной Windows всё равно вернётся он (fallback)
    only_win7 = {"tag_name": "v9", "assets": [{"name": "winLoadXRAY-win7.exe", "browser_download_url": "u7"}]}
    assert pick_asset(only_win7, win7=False) == ("v9", "u7")
