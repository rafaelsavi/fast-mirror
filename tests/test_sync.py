import os
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../src')))

from core.backend import CompareDirs, SyncDirs
from core.file import CstmPath, File, compare_files
from core.mirror import MirrorDatabase
from gui.widgets import Action
from utils.utils import CompareMethod, DirectoryPair


def test_cstmpath_get_from_dir_exclusions_on_windows(tmp_path):
    root = tmp_path / 'ScanRoot'
    sub1 = root / 'SubFolder'
    sub2 = root / 'IgnoredFolder'
    sub1.mkdir(parents=True)
    sub2.mkdir(parents=True)

    keep_file = sub1 / 'keep.txt'
    keep_file.write_text('keep')
    ignored_file = sub2 / 'skip.txt'
    ignored_file.write_text('skip')
    ext_ignored = sub1 / 'skip.tmp'
    ext_ignored.write_text('skip')

    exclude = ['IgnoredFolder/*', '*.tmp']
    scanned = CstmPath.get_from_dir(str(root), exclude=exclude)
    scanned_names = {p.name for p in scanned}

    assert 'keep.txt' in scanned_names
    assert 'skip.txt' not in scanned_names
    assert 'skip.tmp' not in scanned_names


def test_cstm_path_get_from_dir_ignores_tmp_files(tmp_path):
    source_dir = tmp_path / 'scan_dir'
    source_dir.mkdir()
    valid_file = source_dir / 'real_photo.jpg'
    tmp_file1 = source_dir / 'video.mp4.tmp'
    tmp_file2 = source_dir / 'backup.zip.tmp.1234_1'

    valid_file.write_text('valid')
    tmp_file1.write_text('tmp1')
    tmp_file2.write_text('tmp2')

    scanned = CstmPath.get_from_dir(source_dir, exclude=[])
    scanned_names = {Path(p).name for p in scanned}

    assert 'real_photo.jpg' in scanned_names
    assert 'video.mp4.tmp' not in scanned_names
    assert 'backup.zip.tmp.1234_1' not in scanned_names


def test_file_class_properties(tmp_path):
    root_s = tmp_path / 's'
    root_t = tmp_path / 't'
    root_s.mkdir()
    root_t.mkdir()

    f_s = root_s / 'file.txt'
    f_t = root_t / 'file.txt'
    f_s.write_text('content')
    shutil.copy2(f_s, f_t)

    cp_s = CstmPath(f_s, root_dir=root_s)
    cp_t = CstmPath(f_t, root_dir=root_t)

    # only source
    f_only_s = File(source=cp_s, target=None)
    assert f_only_s.only_source is True
    assert f_only_s.only_target is False
    assert f_only_s.in_both is False

    # only target
    f_only_t = File(source=None, target=cp_t)
    assert f_only_t.only_source is False
    assert f_only_t.only_target is True
    assert f_only_t.in_both is False

    # in both, same relative path
    f_both = File(source=cp_s, target=cp_t)
    assert f_both.in_both is True
    assert f_both.moved is False
    f_both.compare()
    assert f_both.same is True
    assert f_both.modified is False
    assert f_both.compare_error is False

    # moved (different rel_to_root)
    f_sub = root_t / 'sub' / 'file.txt'
    f_sub.parent.mkdir()
    f_sub.write_text('content')
    cp_sub = CstmPath(f_sub, root_dir=root_t)
    f_moved = File(source=cp_s, target=cp_sub)
    assert f_moved.in_both is True
    assert f_moved.moved is True


def test_syncdirs_execution_order(monkeypatch, tmp_path):
    call_order: list[str] = []

    monkeypatch.setattr(SyncDirs, 'move_files', lambda self: call_order.append('move'))
    monkeypatch.setattr(SyncDirs, 'delete_files', lambda self: call_order.append('delete'))
    monkeypatch.setattr(SyncDirs, 'copy_files', lambda self: call_order.append('copy'))
    monkeypatch.setattr(SyncDirs, 'delete_empty_dirs', lambda self: call_order.append('prune'))
    monkeypatch.setattr(SyncDirs, 'print_errors', lambda self: None)

    source = tmp_path / 's'
    target = tmp_path / 't'
    source.mkdir()
    target.mkdir()
    f_src = CstmPath(source / 'a.txt', root_dir=source)
    f_tgt = CstmPath(target / 'a.txt', root_dir=target)

    SyncDirs(
        files_to_copy=[(f_src, f_tgt)],
        files_to_move=[],
        files_to_delete=[],
        mirror=None,  # type: ignore
        root_gui=None,
        dirs=[DirectoryPair(str(source), str(target))],
        confirm_sync=False,
    )

    assert call_order == ['move', 'delete', 'copy', 'prune']


def test_compare_dirs_classifies_copy_move_delete(tmp_path):
    source = tmp_path / 'source'
    target = tmp_path / 'target'
    source.mkdir()
    target.mkdir()

    # 1. Unchanged file (identical content and mtime)
    unchanged_src = source / 'unchanged.txt'
    unchanged_tgt = target / 'unchanged.txt'
    unchanged_src.write_text('same')
    shutil.copy2(unchanged_src, unchanged_tgt)

    # 2. New file (source only)
    new_src = source / 'new.txt'
    new_src.write_text('new')

    # 3. Obsolete file (target only)
    obsolete_tgt = target / 'obsolete.txt'
    obsolete_tgt.write_text('obsolete')

    # 4. Modified file (exists in both, but content differs)
    mod_src = source / 'modified.txt'
    mod_tgt = target / 'modified.txt'
    mod_src.write_text('source version v2')
    mod_tgt.write_text('target version v1')
    os.utime(mod_src, (time.time() - 10, time.time() - 10))
    os.utime(mod_tgt, (time.time() - 500, time.time() - 500))

    # 5. Moved file (source is in subfolder, target has same name/content in root)
    moved_src = source / 'subfolder' / 'moved.txt'
    moved_src.parent.mkdir()
    moved_src.write_text('unique moved content')
    moved_tgt = target / 'moved.txt'
    shutil.copy2(moved_src, moved_tgt)

    mirror_db_path = str(tmp_path / 'mirror.db')
    mirror = MirrorDatabase(path=mirror_db_path)

    dirs = [DirectoryPair(str(source), str(target))]
    compare = CompareDirs(mirror=mirror, dirs=dirs, exclusions=[])

    copy_sources = [str(s) for s, _ in compare.files_to_copy]
    assert str(new_src) in copy_sources
    assert str(mod_src) in copy_sources
    assert str(unchanged_src) not in copy_sources

    assert len(compare.files_to_move) == 1
    move_src, move_dst = compare.files_to_move[0]
    assert str(move_src) == str(moved_tgt)
    assert str(move_dst) == str(target / 'subfolder' / 'moved.txt')

    delete_targets = [str(t) for t in compare.files_to_delete]
    assert str(obsolete_tgt) in delete_targets
    assert str(unchanged_tgt) not in delete_targets


def test_compare_dirs_respects_exclusions(tmp_path):
    source = tmp_path / 'source'
    target = tmp_path / 'target'
    source.mkdir()
    target.mkdir()

    keep = source / 'keep.txt'
    keep.write_text('keep')
    ignored = source / 'temp.log'
    ignored.write_text('log')
    git_file = source / '.git' / 'config'
    git_file.parent.mkdir()
    git_file.write_text('git')

    mirror = MirrorDatabase(path=str(tmp_path / 'mirror.db'))
    dirs = [DirectoryPair(str(source), str(target))]
    compare = CompareDirs(mirror=mirror, dirs=dirs, exclusions=['*.log', '.git/*'])

    copy_paths = [str(s) for s, _ in compare.files_to_copy]
    assert str(keep) in copy_paths
    assert str(ignored) not in copy_paths
    assert str(git_file) not in copy_paths


def test_syncdirs_end_to_end_execution(tmp_path):
    source = tmp_path / 'source'
    target = tmp_path / 'target'
    source.mkdir()
    target.mkdir()

    new_src = source / 'new.txt'
    new_src.write_text('new content')

    mod_src = source / 'mod.txt'
    mod_tgt = target / 'mod.txt'
    mod_src.write_text('updated mod')
    mod_tgt.write_text('old mod')
    os.utime(mod_src, (time.time() - 10, time.time() - 10))
    os.utime(mod_tgt, (time.time() - 500, time.time() - 500))

    obs_tgt = target / 'obsolete.txt'
    obs_tgt.write_text('old obsolete')

    moved_src = source / 'sub' / 'moved.txt'
    moved_src.parent.mkdir()
    moved_src.write_text('moved file')
    moved_tgt = target / 'old_sub' / 'moved.txt'
    moved_tgt.parent.mkdir()
    shutil.copy2(moved_src, moved_tgt)

    mirror_db_path = str(tmp_path / 'mirror.db')
    mirror = MirrorDatabase(path=mirror_db_path)
    dirs = [DirectoryPair(str(source), str(target))]

    compare = CompareDirs(mirror=mirror, dirs=dirs, exclusions=[])

    SyncDirs(
        files_to_copy=compare.files_to_copy,
        files_to_move=compare.files_to_move,
        files_to_delete=compare.files_to_delete,
        mirror=mirror,
        root_gui=None,
        dirs=dirs,
        default_actions=[Action.COPY, Action.MOVE, Action.DELETE],
        confirm_sync=False,
    )

    assert (target / 'new.txt').is_file()
    assert (target / 'new.txt').read_text() == 'new content'
    assert (target / 'mod.txt').read_text() == 'updated mod'
    assert not obs_tgt.exists()
    assert (target / 'sub' / 'moved.txt').is_file()
    assert not moved_tgt.exists()

    assert not (target / 'old_sub').exists()
    assert target.is_dir()
    assert source.is_dir()


def test_delete_empty_dirs_preserves_root_directory(tmp_path):
    source = tmp_path / 'source_root'
    target = tmp_path / 'target_root'
    source.mkdir()
    target.mkdir()

    nested = target / 'level1' / 'level2'
    nested.mkdir(parents=True)

    mirror = MirrorDatabase(path=str(tmp_path / 'mirror.db'))
    dirs = [DirectoryPair(str(source), str(target))]

    sync = SyncDirs(
        files_to_copy=[],
        files_to_move=[],
        files_to_delete=[],
        mirror=mirror,
        root_gui=None,
        dirs=dirs,
        confirm_sync=False,
    )

    sync.files_deleted = [(str(nested / 'fake_file.txt'), True)]
    sync.delete_empty_dirs()

    assert not nested.exists()
    assert not (target / 'level1').exists()
    assert target.is_dir()
    assert source.is_dir()


def test_copy_files_jit_self_healing(tmp_path):
    source_dir = tmp_path / 'Source'
    target_dir = tmp_path / 'Target'
    source_dir.mkdir()
    target_dir.mkdir()

    source_file = source_dir / 'photo.jpg'
    target_file = target_dir / 'photo.jpg'
    payload = b'image payload content'
    source_file.write_bytes(payload)
    target_file.write_bytes(payload)

    s_stat = os.stat(source_file)
    os.utime(target_file, (s_stat.st_atime, s_stat.st_mtime))

    db_path = str(tmp_path / 'mirror.db')
    mirror = MirrorDatabase(path=db_path)
    assert not mirror.exists(str(target_dir), str(target_file))

    dirs = [DirectoryPair(source=str(source_dir), target=str(target_dir))]
    sync = SyncDirs(
        files_to_copy=[],
        files_to_move=[],
        files_to_delete=[],
        mirror=mirror,
        root_gui=None,
        dirs=dirs,
        confirm_sync=False,
    )
    sync.files_requested_to_copy = [(str(source_file), str(target_file))]

    old_target_mtime = os.stat(target_file).st_mtime
    sync.copy_files()

    assert len(sync.files_copied) == 1
    assert sync.files_copied[0][1] is True
    assert mirror.exists(str(target_dir), str(target_file))
    assert os.stat(target_file).st_mtime == old_target_mtime


def test_delete_files_jit_phantom_cleanup(tmp_path):
    target_dir = tmp_path / 'Target'
    target_dir.mkdir()
    phantom_file = target_dir / 'deleted_externally.txt'

    db_path = str(tmp_path / 'mirror.db')
    mirror = MirrorDatabase(path=db_path)

    mirror.add_path(str(target_dir), CstmPath(str(phantom_file), stats_hash='stats_hash_123'))
    assert mirror.exists(str(target_dir), str(phantom_file))

    dirs = [DirectoryPair(source=str(tmp_path / 'Source'), target=str(target_dir))]
    sync = SyncDirs(
        files_to_copy=[],
        files_to_move=[],
        files_to_delete=[],
        mirror=mirror,
        root_gui=None,
        dirs=dirs,
        confirm_sync=False,
    )
    sync.files_requested_to_delete = [str(phantom_file)]
    sync.delete_files()

    assert len(sync.files_deleted) == 1
    assert sync.files_deleted[0][1] is True
    assert not mirror.exists(str(target_dir), str(phantom_file))


def test_move_files_jit_self_healing(tmp_path):
    target_dir = tmp_path / 'Target'
    target_dir.mkdir()
    old_target = target_dir / 'old_sub' / 'file.txt'
    new_target = target_dir / 'new_sub' / 'file.txt'
    new_target.parent.mkdir(parents=True)
    new_target.write_text('moved file data')

    db_path = str(tmp_path / 'mirror.db')
    mirror = MirrorDatabase(path=db_path)

    mirror.add_path(str(target_dir), CstmPath(str(old_target), stats_hash='old_hash'))

    assert mirror.exists(str(target_dir), str(old_target))
    assert not mirror.exists(str(target_dir), str(new_target))

    dirs = [DirectoryPair(source=str(tmp_path / 'Source'), target=str(target_dir))]
    sync = SyncDirs(
        files_to_copy=[],
        files_to_move=[],
        files_to_delete=[],
        mirror=mirror,
        root_gui=None,
        dirs=dirs,
        confirm_sync=False,
    )
    sync.files_requested_to_move = [(str(old_target), str(new_target))]
    sync.move_files()

    assert len(sync.files_moved) == 1
    assert sync.files_moved[0][1] is True
    assert not mirror.exists(str(target_dir), str(old_target))
    assert mirror.exists(str(target_dir), str(new_target))


def test_move_files_purges_phantom_record(tmp_path):
    target_dir = tmp_path / 'Target'
    target_dir.mkdir()
    source_file = tmp_path / 'Source' / 'ghost.txt'
    target_file = target_dir / 'ghost.txt'

    db_path = str(tmp_path / 'mirror.db')
    mirror = MirrorDatabase(path=db_path)
    mirror.add_path(str(target_dir), CstmPath(str(source_file), stats_hash='phantom_hash'))
    assert mirror.exists(str(target_dir), str(source_file))

    dirs = [DirectoryPair(source=str(tmp_path / 'Source'), target=str(target_dir))]
    sync = SyncDirs(
        files_to_copy=[],
        files_to_move=[],
        files_to_delete=[],
        mirror=mirror,
        root_gui=None,
        dirs=dirs,
        confirm_sync=False,
    )
    sync.files_requested_to_move = [(str(source_file), str(target_file))]
    sync.move_files()

    assert len(sync.files_moved) == 1
    assert sync.files_moved[0][1] is False
    assert not mirror.exists(str(target_dir), str(source_file))


def test_preflight_directory_pair_validation(tmp_path):
    db_path = str(tmp_path / 'mirror.db')
    mirror = MirrorDatabase(path=db_path)
    dirs = [DirectoryPair(source=str(tmp_path / 'Source'), target=str(tmp_path / 'Target'))]

    sync = SyncDirs(
        files_to_copy=[],
        files_to_move=[],
        files_to_delete=[],
        mirror=mirror,
        root_gui=None,
        dirs=dirs,
        confirm_sync=False,
    )

    invalid_target = 'Z:\\Unmapped\\outside.txt'
    sync.files_requested_to_delete = [invalid_target]
    sync.delete_files()

    assert len(sync.files_deleted) == 1
    assert sync.files_deleted[0] == (invalid_target, False)


def test_sync_dirs_cancel_cooperative(tmp_path):
    source_dir = tmp_path / 'Source'
    target_dir = tmp_path / 'Target'
    source_dir.mkdir()
    target_dir.mkdir()

    f1 = source_dir / '1.txt'
    f2 = source_dir / '2.txt'
    f1.write_text('1')
    f2.write_text('2')

    db_path = str(tmp_path / 'mirror.db')
    mirror = MirrorDatabase(path=db_path)
    dirs = [DirectoryPair(source=str(source_dir), target=str(target_dir))]

    sync = SyncDirs(
        files_to_copy=[],
        files_to_move=[],
        files_to_delete=[],
        mirror=mirror,
        root_gui=None,
        dirs=dirs,
        confirm_sync=False,
    )
    sync.files_requested_to_copy = [
        (str(f1), str(target_dir / '1.txt')),
        (str(f2), str(target_dir / '2.txt')),
    ]

    sync.cancel()
    sync.copy_files()

    assert len(sync.files_copied) == 0
    assert not (target_dir / '1.txt').exists()
    assert not (target_dir / '2.txt').exists()


def test_copy_files_skips_when_source_missing(tmp_path):
    source_dir = tmp_path / 'Source'
    target_dir = tmp_path / 'Target'
    source_dir.mkdir()
    target_dir.mkdir()
    missing_source = source_dir / 'missing.txt'
    target_file = target_dir / 'missing.txt'

    db_path = str(tmp_path / 'mirror.db')
    mirror = MirrorDatabase(path=db_path)
    dirs = [DirectoryPair(source=str(source_dir), target=str(target_dir))]

    sync = SyncDirs(
        files_to_copy=[],
        files_to_move=[],
        files_to_delete=[],
        mirror=mirror,
        root_gui=None,
        dirs=dirs,
        confirm_sync=False,
    )
    sync.files_requested_to_copy = [(str(missing_source), str(target_file))]
    sync.copy_files()

    assert sync.files_copied == [((str(missing_source), str(target_file)), False)]
    assert not target_file.exists()


def test_sync_dirs_progress_callback(tmp_path):
    source_dir = tmp_path / 'Source'
    target_dir = tmp_path / 'Target'
    source_dir.mkdir()
    target_dir.mkdir()

    f1 = source_dir / 'f1.txt'
    f2 = source_dir / 'f2.txt'
    f1.write_text('content1')
    f2.write_text('content2')

    db_path = str(tmp_path / 'mirror.db')
    mirror = MirrorDatabase(path=db_path)
    dirs = [DirectoryPair(source=str(source_dir), target=str(target_dir))]

    progress_events: list[tuple[str, int, int]] = []

    def on_progress(action: str, current: int, total: int, bytes_transferred: int, current_file: str, speed: str):
        progress_events.append((action, current, total))
        if current == 1:
            # Deliberately raise exception to test callback robustness
            raise RuntimeError('Simulated transient UI callback error')

    sync = SyncDirs(
        files_to_copy=[],
        files_to_move=[],
        files_to_delete=[],
        mirror=mirror,
        root_gui=None,
        dirs=dirs,
        confirm_sync=False,
        progress_callback=on_progress,
    )
    sync.files_requested_to_copy = [
        (str(f1), str(target_dir / 'f1.txt')),
        (str(f2), str(target_dir / 'f2.txt')),
    ]
    sync.copy_files()

    # Verify both files copied successfully despite callback exception
    assert (target_dir / 'f1.txt').exists()
    assert (target_dir / 'f2.txt').exists()
    assert len(sync.files_copied) == 2
    assert all(success for _, success in sync.files_copied)

    # Verify callback was called for both items
    assert len(progress_events) == 2
    assert progress_events[0] == ('copy', 1, 2)
    assert progress_events[1] == ('copy', 2, 2)


def test_execute_batch_success_and_error(tmp_path):
    dirs = [DirectoryPair(source=str(tmp_path / 'Source'), target=str(tmp_path / 'Target'))]
    sync = SyncDirs(
        files_to_copy=[],
        files_to_move=[],
        files_to_delete=[],
        mirror=None,  # type: ignore[arg-type]
        root_gui=None,
        dirs=dirs,
        confirm_sync=False,
    )

    items = ['item1.txt', 'item2.txt', 'item3.txt']

    def mock_action(item: str, i: int, total: int) -> tuple[bool, int]:
        if item == 'item2.txt':
            raise OSError('Disk I/O failure')
        if item == 'item3.txt':
            return False, 0
        return True, 1024

    results = sync._execute_batch(items, 'copy', mock_action)
    assert len(results) == 3
    assert results[0] == ('item1.txt', True)
    assert results[1] == ('item2.txt', False)
    assert results[2] == ('item3.txt', False)


def test_execute_batch_single_param_action_fn(tmp_path):
    dirs = [DirectoryPair(source=str(tmp_path / 'Source'), target=str(tmp_path / 'Target'))]
    sync = SyncDirs(
        files_to_copy=[],
        files_to_move=[],
        files_to_delete=[],
        mirror=None,  # type: ignore[arg-type]
        root_gui=None,
        dirs=dirs,
        confirm_sync=False,
    )

    items = [('src1', 'tgt1'), ('src2', 'tgt2')]

    def mock_action(item: tuple[str, str]) -> bool:
        return item[0] == 'src1'

    results = sync._execute_batch(items, 'move', mock_action)
    assert results == [(('src1', 'tgt1'), True), (('src2', 'tgt2'), False)]


def test_execute_batch_cancellation_midway(tmp_path):
    dirs = [DirectoryPair(source=str(tmp_path / 'Source'), target=str(tmp_path / 'Target'))]
    sync = SyncDirs(
        files_to_copy=[],
        files_to_move=[],
        files_to_delete=[],
        mirror=None,  # type: ignore[arg-type]
        root_gui=None,
        dirs=dirs,
        confirm_sync=False,
    )

    items = ['a.txt', 'b.txt', 'c.txt']
    processed = []

    def mock_action(item: str, i: int, total: int) -> tuple[bool, int]:
        processed.append(item)
        if item == 'a.txt':
            sync.cancel()
        return True, 0

    results = sync._execute_batch(items, 'delete', mock_action)
    assert processed == ['a.txt']
    assert len(results) == 1
    assert results[0] == ('a.txt', True)


def test_compare_dirs_scan_progress_callback(tmp_path):
    src1 = tmp_path / 'src1'
    tgt1 = tmp_path / 'tgt1'
    src2 = tmp_path / 'src2'
    tgt2 = tmp_path / 'tgt2'
    for p in (src1, tgt1, src2, tgt2):
        p.mkdir()
    (src1 / 'f1.txt').write_text('1')
    (src2 / 'f2.txt').write_text('2')

    dirs = [
        DirectoryPair(str(src1), str(tgt1)),
        DirectoryPair(str(src2), str(tgt2)),
    ]
    mirror = MirrorDatabase(path=str(tmp_path / 'mirror.db'))

    events: list[tuple[str, int, int, str]] = []

    def on_progress(action: str, current: int, total: int, current_path: str):
        events.append((action, current, total, current_path))

    CompareDirs(
        mirror=mirror,
        dirs=dirs,
        exclusions=[],
        progress_callback=on_progress,
    )

    assert events == [
        ('Scanning', 1, 4, str(src1)),
        ('Scanning', 2, 4, str(src2)),
        ('Scanning', 3, 4, str(tgt1)),
        ('Scanning', 4, 4, str(tgt2)),
        ('Comparing', 4, 4, ''),
    ]


def test_sync_case_rename_directory_reconciles_target_disk_and_mirror(tmp_path):
    """Verify that case rename of a parent directory reconciles physical disk casing on target and mirror DB."""
    from gui.confirmation_popup import _format_move_origin

    source = tmp_path / 'Source'
    target = tmp_path / 'Target'
    source.mkdir()
    target.mkdir()

    # Target currently has lowercase 'vendraminis'
    tgt_folder = target / '04 - Encontro vendraminis Caeté' / 'RAW'
    tgt_folder.mkdir(parents=True)
    filenames = [
        '20160402_194733 Encontro Vendraminis Caeté.JPG',
        '20160402_194733 Encontro Vendraminis Caeté.RW2',
        '20160402_194733 Encontro Vendraminis Caeté.xmp',
    ]
    for fn in filenames:
        (tgt_folder / fn).write_text(f'data for {fn}')

    # Source has uppercase 'Vendraminis'
    src_folder = source / '04 - Encontro Vendraminis Caeté' / 'RAW'
    src_folder.mkdir(parents=True)
    for fn in filenames:
        (src_folder / fn).write_text(f'data for {fn}')
        shutil.copystat(src_folder / fn, tgt_folder / fn)

    db_path = str(tmp_path / 'mirror.db')
    mirror = MirrorDatabase(path=db_path)
    dirs = [DirectoryPair(str(source), str(target))]

    # Compare
    compare = CompareDirs(mirror=mirror, dirs=dirs, exclusions=[])
    assert len(compare.files_to_move) == 3
    assert len(compare.files_to_copy) == 0
    assert len(compare.files_to_delete) == 0

    for src_path, tgt_path in compare.files_to_move:
        reason = _format_move_origin(str(src_path), str(tgt_path))
        assert reason == 'Case rename: 04 - Encontro vendraminis Caeté → 04 - Encontro Vendraminis Caeté'

    # Sync
    sync = SyncDirs(
        files_to_copy=compare.files_to_copy,
        files_to_move=compare.files_to_move,
        files_to_delete=compare.files_to_delete,
        mirror=mirror,
        root_gui=None,
        dirs=dirs,
        default_actions=[Action.COPY, Action.MOVE, Action.DELETE],
        confirm_sync=False,
    )

    assert len(sync.files_moved) == 3
    assert all(success for _, success in sync.files_moved)

    # Verify physical disk directory on target has uppercase 'Vendraminis'
    target_entries = os.listdir(target)
    assert '04 - Encontro Vendraminis Caeté' in target_entries
    assert '04 - Encontro vendraminis Caeté' not in target_entries

    # Verify all files exist in the renamed folder
    new_tgt_folder = target / '04 - Encontro Vendraminis Caeté' / 'RAW'
    assert new_tgt_folder.is_dir()
    for fn in filenames:
        assert (new_tgt_folder / fn).is_file()
        assert (new_tgt_folder / fn).read_text() == f'data for {fn}'
        assert mirror.exists(str(target), str(new_tgt_folder / fn))

    # Rescan / Re-compare should find zero pending changes
    compare2 = CompareDirs(mirror=mirror, dirs=dirs, exclusions=[])
    assert len(compare2.files_to_move) == 0
    assert len(compare2.files_to_copy) == 0
    assert len(compare2.files_to_delete) == 0


def test_sync_case_rename_file_reconciles_target_disk_and_mirror(tmp_path):
    """Verify that case rename of a single file reconciles physical disk casing on target and mirror DB."""
    source = tmp_path / 'Source'
    target = tmp_path / 'Target'
    source.mkdir()
    target.mkdir()

    (source / 'IMAGE.JPG').write_text('pixels')
    (target / 'image.jpg').write_text('pixels')
    shutil.copystat(source / 'IMAGE.JPG', target / 'image.jpg')

    db_path = str(tmp_path / 'mirror.db')
    mirror = MirrorDatabase(path=db_path)
    dirs = [DirectoryPair(str(source), str(target))]

    compare = CompareDirs(mirror=mirror, dirs=dirs, exclusions=[])
    assert len(compare.files_to_move) == 1
    assert len(compare.files_to_copy) == 0
    assert len(compare.files_to_delete) == 0

    sync = SyncDirs(
        files_to_copy=compare.files_to_copy,
        files_to_move=compare.files_to_move,
        files_to_delete=compare.files_to_delete,
        mirror=mirror,
        root_gui=None,
        dirs=dirs,
        default_actions=[Action.COPY, Action.MOVE, Action.DELETE],
        confirm_sync=False,
    )

    assert len(sync.files_moved) == 1
    assert 'IMAGE.JPG' in os.listdir(target)
    assert 'image.jpg' not in os.listdir(target)
    assert (target / 'IMAGE.JPG').read_text() == 'pixels'
    assert mirror.exists(str(target), str(target / 'IMAGE.JPG'))


def test_full_roundtrip_sync_multiple_folders_mixed(tmp_path):
    """Test full CompareDirs + SyncDirs workflow with multiple folders: one renamed case-only, one normal."""
    source = tmp_path / 'Source'
    target = tmp_path / 'Target'
    source.mkdir()
    target.mkdir()

    # Folder 1: Case rename
    (source / 'Album_One').mkdir()
    (target / 'album_one').mkdir()
    for i in range(5):
        (source / 'Album_One' / f'img_{i}.jpg').write_text(f'img {i}')
        (target / 'album_one' / f'img_{i}.jpg').write_text(f'img {i}')
        shutil.copystat(source / 'Album_One' / f'img_{i}.jpg', target / 'album_one' / f'img_{i}.jpg')

    # Folder 2: Normal new file to copy
    (source / 'Album_Two').mkdir()
    (source / 'Album_Two' / 'new.txt').write_text('new text')

    # Folder 3: Normal delete
    (target / 'Album_Old').mkdir()
    (target / 'Album_Old' / 'stale.txt').write_text('stale')

    mirror = MirrorDatabase(path=str(tmp_path / 'mirror.db'))
    dirs = [DirectoryPair(str(source), str(target))]

    compare = CompareDirs(mirror=mirror, dirs=dirs, exclusions=[])
    assert len(compare.files_to_move) == 5
    assert len(compare.files_to_copy) == 1
    assert len(compare.files_to_delete) == 1

    sync = SyncDirs(
        files_to_copy=compare.files_to_copy,
        files_to_move=compare.files_to_move,
        files_to_delete=compare.files_to_delete,
        mirror=mirror,
        root_gui=None,
        dirs=dirs,
        default_actions=[Action.COPY, Action.MOVE, Action.DELETE],
        confirm_sync=False,
    )

    assert len(sync.files_moved) == 5
    assert len(sync.files_copied) == 1
    assert len(sync.files_deleted) == 1

    # Verify Folder 1 is now uppercase on disk
    assert 'Album_One' in os.listdir(target)
    assert 'album_one' not in os.listdir(target)

    # Verify Folder 2 was copied
    assert (target / 'Album_Two' / 'new.txt').read_text() == 'new text'

    # Verify Folder 3 was deleted
    assert not (target / 'Album_Old').exists()

    # Re-compare should be completely clean
    compare2 = CompareDirs(mirror=mirror, dirs=dirs, exclusions=[])
    assert len(compare2.files_to_move) == 0
    assert len(compare2.files_to_copy) == 0
    assert len(compare2.files_to_delete) == 0


def test_compare_files_metadata_sub_2s_tolerance_and_threshold(tmp_path):
    """Verify METADATA comparison tolerates <2s FAT/SMB mtime jitter while flagging >=2s deltas."""
    f1 = tmp_path / 'src.bin'
    f2 = tmp_path / 'tgt.bin'
    f1.write_bytes(b'payload-123')
    f2.write_bytes(b'payload-123')

    base = 1700000000.0
    os.utime(f1, (base + 1.5, base + 1.5))
    os.utime(f2, (base, base))
    assert compare_files(CstmPath(f1), CstmPath(f2), CompareMethod.METADATA) == (True, True)

    os.utime(f1, (base + 2.5, base + 2.5))
    assert compare_files(CstmPath(f1), CstmPath(f2), CompareMethod.METADATA) == (True, False)


def test_compare_dirs_preserves_compare_error_files(tmp_path, monkeypatch):
    """Verify compare failures are removed from sync candidates yet retained in compare_error_files."""
    import core.file as file_mod

    source = tmp_path / 'src'
    target = tmp_path / 'tgt'
    source.mkdir()
    target.mkdir()
    (source / 'ok.txt').write_text('ok')
    (target / 'ok.txt').write_text('ok')
    (source / 'bad.txt').write_text('bad')
    (target / 'bad.txt').write_text('bad')

    orig_compare = file_mod.compare_files

    def fake_compare(f1, f2, comparison_method=CompareMethod.METADATA, **kwargs):
        if f1.name == 'bad.txt':
            return False, False
        return orig_compare(f1, f2, comparison_method=comparison_method, **kwargs)

    monkeypatch.setattr(file_mod, 'compare_files', fake_compare)

    mirror = MirrorDatabase(path=str(tmp_path / 'mirror.db'))
    compare = CompareDirs(
        mirror=mirror,
        dirs=[DirectoryPair(str(source), str(target))],
        exclusions=[],
        use_mirror=False,
    )

    assert len(compare.compare_error_files) == 1
    assert compare.compare_error_files[0].name == 'bad.txt'
    assert all(f.name != 'bad.txt' for f in compare.linked_files)
    assert len(compare.files_to_copy) == 0


def test_sync_reconciles_case_only_rename_with_copy_only_unattended(tmp_path):
    """Verify unattended copy-only sync still reconciles case-only renames without executing general moves."""
    source = tmp_path / 'Source'
    target = tmp_path / 'Target'
    (source / 'CaseDir').mkdir(parents=True)
    (target / 'casedir').mkdir(parents=True)
    (source / 'CaseDir' / 'photo.jpg').write_text('same-data')
    (target / 'casedir' / 'photo.jpg').write_text('same-data')
    shutil.copystat(source / 'CaseDir' / 'photo.jpg', target / 'casedir' / 'photo.jpg')

    (source / 'MovedDir').mkdir(parents=True)
    (target / 'OldDir').mkdir(parents=True)
    (source / 'MovedDir' / 'moved.jpg').write_text('moved-data')
    (target / 'OldDir' / 'moved.jpg').write_text('moved-data')
    shutil.copystat(source / 'MovedDir' / 'moved.jpg', target / 'OldDir' / 'moved.jpg')

    mirror = MirrorDatabase(path=str(tmp_path / 'mirror.db'))
    dirs = [DirectoryPair(str(source), str(target))]
    compare = CompareDirs(mirror=mirror, dirs=dirs, exclusions=[])
    assert len(compare.files_to_move) == 2

    sync = SyncDirs(
        files_to_copy=compare.files_to_copy,
        files_to_move=compare.files_to_move,
        files_to_delete=compare.files_to_delete,
        mirror=mirror,
        root_gui=None,
        dirs=dirs,
        default_actions=[Action.COPY],
        confirm_sync=False,
    )

    assert len(sync.files_moved) == 1
    assert 'CaseDir' in os.listdir(target)
    assert (target / 'OldDir' / 'moved.jpg').exists()
    assert not (target / 'MovedDir').exists()


def test_content_comparison_bypasses_stale_mirror_cache(tmp_path):
    """Verify CompareMethod.CONTENT scans target disk directly even when use_mirror=True."""
    source = tmp_path / 'src'
    target = tmp_path / 'tgt'
    source.mkdir()
    target.mkdir()

    (source / 'a.bin').write_bytes(b'AAAA')
    (target / 'a.bin').write_bytes(b'AAAA')
    shutil.copystat(source / 'a.bin', target / 'a.bin')

    (source / 'b.bin').write_bytes(b'BBBB')
    (target / 'b.bin').write_bytes(b'BBBB')
    shutil.copystat(source / 'b.bin', target / 'b.bin')

    mirror = MirrorDatabase(path=str(tmp_path / 'mirror.db'))
    dirs = [DirectoryPair(str(source), str(target))]

    # Populate mirror cache
    CompareDirs(mirror=mirror, dirs=dirs, exclusions=[], use_mirror=False, increment_mirror=True)
    assert mirror.size(str(target)) == 2

    # Externally alter target content (preserving size & mtime) and delete another file
    (target / 'a.bin').write_bytes(b'ZZZZ')
    shutil.copystat(source / 'a.bin', target / 'a.bin')
    (target / 'b.bin').unlink()

    compare = CompareDirs(
        mirror=mirror,
        dirs=dirs,
        exclusions=[],
        comparison_method=CompareMethod.CONTENT,
        use_mirror=True,
        increment_mirror=False,
    )

    copied_names = sorted(src.name for src, _ in compare.files_to_copy)
    assert copied_names == ['a.bin', 'b.bin']
    assert len(compare.compare_error_files) == 0


def test_backend_has_no_gui_or_tkinter_imports():
    """Verify core.backend remains completely decoupled from tkinter and gui modules."""
    import ast
    from pathlib import Path

    backend_path = Path(__file__).resolve().parent.parent / 'src' / 'core' / 'backend.py'
    tree = ast.parse(backend_path.read_text(encoding='utf-8'))

    forbidden_roots = ('tkinter', 'gui')
    top_level_imports: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split('.')[0] in forbidden_roots:
                    top_level_imports.append(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module and node.module.split('.')[0] in forbidden_roots:
            top_level_imports.append(node.module)

    assert top_level_imports == []


def test_sync_dirs_headless_confirm_callback(tmp_path):
    """Verify SyncDirs can run confirmation headlessly via confirm_callback without root_gui."""
    source_dir = tmp_path / 'Source'
    target_dir = tmp_path / 'Target'
    source_dir.mkdir()
    target_dir.mkdir()

    f1 = source_dir / 'keep.txt'
    f2 = source_dir / 'skip.txt'
    f1.write_text('keep')
    f2.write_text('skip')

    mirror = MirrorDatabase(path=str(tmp_path / 'mirror.db'))
    dirs = [DirectoryPair(source=str(source_dir), target=str(target_dir))]
    compare = CompareDirs(mirror=mirror, dirs=dirs, exclusions=[])

    # 1. Cancelled via callback -> zero files copied
    cancelled_sync = SyncDirs(
        files_to_copy=compare.files_to_copy,
        files_to_move=compare.files_to_move,
        files_to_delete=compare.files_to_delete,
        mirror=mirror,
        root_gui=None,
        dirs=dirs,
        confirm_sync=True,
        confirm_callback=lambda *_: (False, [], [], []),
    )
    assert cancelled_sync.files_copied == []
    assert not (target_dir / 'keep.txt').exists()

    # 2. Proceed via callback with filtered file selection -> only 'keep.txt' copied
    def approve_only_keep(to_copy, to_move, to_delete, defaults):
        selected = [(str(s), str(t)) for s, t in to_copy if s.name == 'keep.txt']
        return True, selected, [], []

    approved_sync = SyncDirs(
        files_to_copy=compare.files_to_copy,
        files_to_move=compare.files_to_move,
        files_to_delete=compare.files_to_delete,
        mirror=mirror,
        root_gui=None,
        dirs=dirs,
        confirm_sync=True,
        confirm_callback=approve_only_keep,
    )
    assert len(approved_sync.files_copied) == 1
    assert approved_sync.files_copied[0][1] is True
    assert (target_dir / 'keep.txt').exists()
    assert not (target_dir / 'skip.txt').exists()


def test_compare_files_content_cancel_mid_file(tmp_path):
    """Verify chunked content comparison aborts cleanly when cancel_requested is triggered."""
    import threading

    from core.file import CstmPath, compare_files

    src = tmp_path / 'src'
    tgt = tmp_path / 'tgt'
    src.mkdir()
    tgt.mkdir()
    f1 = src / 'data.bin'
    f2 = tgt / 'data.bin'
    f1.write_bytes(b'1234' * (64 * 1024))
    f2.write_bytes(b'1234' * (64 * 1024))

    p1 = CstmPath(f1, root_dir=src)
    p2 = CstmPath(f2, root_dir=tgt)
    cancel_ev = threading.Event()
    cancel_ev.set()

    success, same = compare_files(
        p1,
        p2,
        comparison_method=CompareMethod.CONTENT,
        cancel_requested=cancel_ev,
        chunk_size=64 * 1024,
    )
    assert (success, same) == (False, False)


def test_sync_move_swap_and_chain_collision_staging(tmp_path):
    """Verify 2-file swaps, 3-file cycles, and multi-step chains preserve all files and mirror entries."""
    source = tmp_path / 'Source'
    target = tmp_path / 'Target'
    source.mkdir()
    target.mkdir()

    # 1. End-to-end case-colliding cross-folder swap discovered by CompareDirs on Windows
    (target / 'Sub1').mkdir()
    (target / 'Sub2').mkdir()
    (source / 'Sub1').mkdir()
    (source / 'Sub2').mkdir()

    f_low_tgt = target / 'Sub1' / 'report.pdf'
    f_up_tgt = target / 'Sub2' / 'REPORT.PDF'
    f_low_tgt.write_bytes(b'low-payload-111')
    f_up_tgt.write_bytes(b'UP-PAYLOAD-2222222')
    os.utime(f_low_tgt, (1_700_000_100.0, 1_700_000_100.0))
    os.utime(f_up_tgt, (1_700_000_200.0, 1_700_000_200.0))

    # Source has them swapped across Sub1 and Sub2
    f_up_src = source / 'Sub1' / 'REPORT.PDF'
    f_low_src = source / 'Sub2' / 'report.pdf'
    f_up_src.write_bytes(b'UP-PAYLOAD-2222222')
    f_low_src.write_bytes(b'low-payload-111')
    os.utime(f_up_src, (1_700_000_200.0, 1_700_000_200.0))
    os.utime(f_low_src, (1_700_000_100.0, 1_700_000_100.0))

    mirror = MirrorDatabase(path=str(tmp_path / 'mirror.db'))
    dirs = [DirectoryPair(str(source), str(target))]

    compare = CompareDirs(mirror=mirror, dirs=dirs, exclusions=[], use_mirror=False, increment_mirror=True)
    assert len(compare.files_to_move) == 2

    sync = SyncDirs(
        files_to_copy=compare.files_to_copy,
        files_to_move=compare.files_to_move,
        files_to_delete=compare.files_to_delete,
        mirror=mirror,
        root_gui=None,
        dirs=dirs,
        default_actions=[Action.COPY, Action.MOVE, Action.DELETE],
        confirm_sync=False,
    )
    assert len(sync.files_moved) == 2
    assert all(ok for _, ok in sync.files_moved)
    assert (target / 'Sub1' / 'REPORT.PDF').read_bytes() == b'UP-PAYLOAD-2222222'
    assert (target / 'Sub2' / 'report.pdf').read_bytes() == b'low-payload-111'
    assert not any('__fm_stage_' in name for sub in ('Sub1', 'Sub2') for name in os.listdir(target / sub))

    # Mirror cache must match Source with zero differences on subsequent cached compare
    followup = CompareDirs(mirror=mirror, dirs=dirs, exclusions=[], use_mirror=True, increment_mirror=False)
    assert followup.files_to_copy == []
    assert followup.files_to_move == []
    assert followup.files_to_delete == []

    # 2. Direct 3-file cycle (a -> b -> c -> a) AND 3-step chain (c1 -> c2 -> c3 -> c4)
    chain_dir = target / 'Chain'
    chain_dir.mkdir()
    for name, text in [
        ('a.txt', 'A'),
        ('b.txt', 'B'),
        ('c.txt', 'C'),
        ('c1.txt', '1'),
        ('c2.txt', '2'),
        ('c3.txt', '3'),
    ]:
        (chain_dir / name).write_text(text)
    mirror.add_path(
        str(target),
        [chain_dir / n for n in ('a.txt', 'b.txt', 'c.txt', 'c1.txt', 'c2.txt', 'c3.txt')],
    )

    batch_sync = SyncDirs(
        files_to_copy=[],
        files_to_move=[],
        files_to_delete=[],
        mirror=mirror,
        root_gui=None,
        dirs=dirs,
        confirm_sync=False,
    )
    batch_sync.files_requested_to_move = [
        # Forward-ordered colliding chain: c1 -> c2, c2 -> c3, c3 -> c4
        (str(chain_dir / 'c1.txt'), str(chain_dir / 'c2.txt')),
        (str(chain_dir / 'c2.txt'), str(chain_dir / 'c3.txt')),
        (str(chain_dir / 'c3.txt'), str(chain_dir / 'c4.txt')),
        # 3-way rotation cycle: a -> b, b -> c, c -> a
        (str(chain_dir / 'a.txt'), str(chain_dir / 'b.txt')),
        (str(chain_dir / 'b.txt'), str(chain_dir / 'c.txt')),
        (str(chain_dir / 'c.txt'), str(chain_dir / 'a.txt')),
    ]
    batch_sync.move_files()

    assert len(batch_sync.files_moved) == 6
    assert all(ok for _, ok in batch_sync.files_moved)
    assert not (chain_dir / 'c1.txt').exists()
    assert (chain_dir / 'c2.txt').read_text() == '1'
    assert (chain_dir / 'c3.txt').read_text() == '2'
    assert (chain_dir / 'c4.txt').read_text() == '3'
    assert (chain_dir / 'a.txt').read_text() == 'C'
    assert (chain_dir / 'b.txt').read_text() == 'A'
    assert (chain_dir / 'c.txt').read_text() == 'B'
    assert not any('__fm_stage_' in name for name in os.listdir(chain_dir))


def test_sync_move_cycle_rolls_back_cleanly_on_mid_cycle_error(tmp_path, monkeypatch):
    """Verify a mid-cycle move failure restores all cycle files and mirror entries with zero leftovers."""
    import core.backend as backend_mod

    source = tmp_path / 'Source'
    target = tmp_path / 'Target'
    source.mkdir()
    target.mkdir()

    for name, content in [('a.txt', 'alpha'), ('b.txt', 'bravo'), ('c.txt', 'charlie')]:
        (target / name).write_text(content)

    mirror = MirrorDatabase(path=str(tmp_path / 'mirror.db'))
    mirror.add_path(str(target), [target / 'a.txt', target / 'b.txt', target / 'c.txt'])
    dirs = [DirectoryPair(str(source), str(target))]

    real_robust_move = backend_mod.robust_move

    def failing_on_b_to_c(src, dst, *args, **kwargs):
        if os.path.basename(str(src)) == 'b.txt' and os.path.basename(str(dst)) == 'c.txt':
            raise PermissionError('Simulated lock on b.txt')
        return real_robust_move(src, dst, *args, **kwargs)

    monkeypatch.setattr(backend_mod, 'robust_move', failing_on_b_to_c)

    sync = SyncDirs(
        files_to_copy=[],
        files_to_move=[],
        files_to_delete=[],
        mirror=mirror,
        root_gui=None,
        dirs=dirs,
        confirm_sync=False,
    )
    sync.files_requested_to_move = [
        (str(target / 'a.txt'), str(target / 'b.txt')),
        (str(target / 'b.txt'), str(target / 'c.txt')),
        (str(target / 'c.txt'), str(target / 'a.txt')),
    ]
    sync.move_files()

    assert len(sync.files_moved) == 3
    assert all(not ok for _, ok in sync.files_moved)
    assert (target / 'a.txt').read_text() == 'alpha'
    assert (target / 'b.txt').read_text() == 'bravo'
    assert (target / 'c.txt').read_text() == 'charlie'
    assert not any('__fm_stage_' in name for name in os.listdir(target))
    cached_rels = sorted(p.rel_to_root for p in mirror.get_paths(str(target)))
    assert cached_rels == ['a.txt', 'b.txt', 'c.txt']
