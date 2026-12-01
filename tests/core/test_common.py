"""Tests for the path, revision and app-info helpers in core.utils.common."""

import os
import sys

from tafor import core
from tafor.core import root
from tafor.core.utils import common


def test_a_packaged_resource_is_resolved_under_the_resources_folder():
    path = common.resourcePath('icons/setting.png')

    assert path == os.path.join(root, 'resources') + os.sep + 'icons/setting.png'
    assert os.path.exists(path)


def test_icon_path_resolves_against_the_resources_icons_folder():
    path = common.iconPath('setting.png')

    assert path == os.path.join(root, 'resources', 'icons', 'setting.png')
    assert os.path.exists(path)


def test_a_missing_resource_falls_back_to_the_root_folder():
    # nothing to find under resources/, so the bare relative path is returned
    path = common.iconPath('no-such-icon.png')

    assert path == os.path.join(root, 'icons', 'no-such-icon.png')
    assert not os.path.exists(path)


def test_a_frozen_build_reads_resources_from_meipass(monkeypatch, tmp_path):
    icon = tmp_path / 'resources' / 'icons'
    icon.mkdir(parents=True)
    (icon / 'setting.png').write_bytes(b'x')
    monkeypatch.setattr(sys, '_MEIPASS', str(tmp_path), raising=False)

    found = common.iconPath('setting.png')

    assert found == os.path.join(str(tmp_path), 'resources', 'icons', 'setting.png')
    assert os.path.exists(found)


def test_an_external_file_is_read_from_beside_the_executable(monkeypatch, tmp_path):
    """sounds/ and i18n/ ship next to tafor.exe so an operator can replace them.

    Under onefile the bundle lives in a temporary directory that is deleted on
    exit, so a file edited there would be gone on the next start. root is the
    exe's directory when frozen, which is where the archive puts these.
    """
    catalog = tmp_path / 'i18n'
    catalog.mkdir()
    (catalog / 'zh_CN.qm').write_bytes(b'x')
    monkeypatch.setattr(core, 'root', str(tmp_path))

    found = common.installPath(os.path.join('i18n', 'zh_CN.qm'))

    assert found == os.path.join(str(tmp_path), 'i18n', 'zh_CN.qm')


def test_an_external_file_ignores_the_unpacked_bundle(monkeypatch, tmp_path):
    """The bundle is scratch space, so a copy inside it must not win.

    This is the whole difference from resourcePath(): onefile extracts to a
    fresh temporary directory per run, so reading sounds/ from there would
    discard an operator's replacement on the next start.
    """
    bundle = tmp_path / '_MEI123456'
    (bundle / 'i18n').mkdir(parents=True)
    (bundle / 'i18n' / 'zh_CN.qm').write_bytes(b'bundled')
    external = tmp_path / 'i18n'
    external.mkdir()
    (external / 'zh_CN.qm').write_bytes(b'replaced')
    monkeypatch.setattr(core, 'root', str(tmp_path))
    monkeypatch.setattr(sys, '_MEIPASS', str(bundle), raising=False)

    found = common.installPath(os.path.join('i18n', 'zh_CN.qm'))

    assert found == os.path.join(str(tmp_path), 'i18n', 'zh_CN.qm')
    assert open(found, 'rb').read() == b'replaced'


def test_an_external_file_falls_back_to_the_source_tree_layout(monkeypatch, tmp_path):
    """A checkout keeps the same files under resources/, so both are tried."""
    catalog = tmp_path / 'resources' / 'sounds'
    catalog.mkdir(parents=True)
    (catalog / 'alarm.wav').write_bytes(b'x')
    monkeypatch.setattr(core, 'root', str(tmp_path))

    found = common.installPath(os.path.join('sounds', 'alarm.wav'))

    assert found == os.path.join(str(tmp_path), 'resources', 'sounds', 'alarm.wav')


def test_a_missing_external_file_still_names_a_real_location(monkeypatch, tmp_path):
    """The release layout is where it belongs, so that is the path to report."""
    monkeypatch.setattr(core, 'root', str(tmp_path))

    found = common.installPath(os.path.join('sounds', 'gone.wav'))

    assert found == os.path.join(str(tmp_path), 'sounds', 'gone.wav')


def test_the_revision_is_a_string_when_running_from_a_checkout():
    assert isinstance(common.revision(), str)


def test_app_info_describes_the_running_environment():
    info = common.appInfo('5.15.11')

    assert info['qt'] == '5.15.11'
    assert info['python'] == sys.version.split()[0]
    assert info['system']
    assert info['machine']
    assert info['release']
    assert info['revision'] == common.revision()


def test_app_info_reports_an_empty_qt_when_none_is_given():
    assert common.appInfo()['qt'] == ''
