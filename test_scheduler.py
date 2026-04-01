#!/usr/bin/env python3
import unittest
from pathlib import Path
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scheduler

class TestScheduler(unittest.TestCase):
    def setUp(self):
        self.test_dir = Path("test_data_dir")
        self.test_dir.mkdir(exist_ok=True)
        self.brand_dir = self.test_dir / "TestBrand"
        self.date_dir = self.brand_dir / "260323"
        self.date_dir.mkdir(parents=True, exist_ok=True)
        # 테스트용 processed_files 백업
        self.backup_db = None
        if scheduler.PROCESSED_FILES_DB.exists():
            self.backup_db = scheduler.PROCESSED_FILES_DB.read_text(encoding='utf-8')

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)
        # processed_files 복원
        if self.backup_db is not None:
            scheduler.PROCESSED_FILES_DB.write_text(self.backup_db, encoding='utf-8')

    def test_get_new_files_detects_new(self):
        """신규 파일이 올바르게 감지되는지 테스트"""
        file1 = self.date_dir / "test_daily.xlsx"
        file1.touch()

        new_files, current_state = scheduler.get_new_files(self.test_dir, {})

        self.assertGreater(len(new_files), 0)
        self.assertTrue(any("test_daily.xlsx" in str(f) for f in new_files))

    def test_get_new_files_ignores_processed(self):
        """이미 처리된 파일은 무시하는지 테스트"""
        file1 = self.date_dir / "processed.xlsx"
        file1.touch()
        mtime = file1.stat().st_mtime

        # 이미 처리된 것으로 등록
        import unicodedata
        processed = {unicodedata.normalize('NFC', str(file1)): mtime}

        new_files, _ = scheduler.get_new_files(self.test_dir, processed)
        self.assertEqual(len(new_files), 0)

    def test_get_new_files_detects_modified(self):
        """수정된 파일이 감지되는지 테스트"""
        file1 = self.date_dir / "modified.xlsx"
        file1.touch()

        import unicodedata
        path_str = unicodedata.normalize('NFC', str(file1))
        # 과거 mtime으로 등록
        processed = {path_str: file1.stat().st_mtime - 100}

        new_files, _ = scheduler.get_new_files(self.test_dir, processed)
        self.assertGreater(len(new_files), 0)

    def test_hidden_files_ignored(self):
        """숨김 파일(.으로 시작)은 무시되는지 테스트"""
        hidden = self.date_dir / ".DS_Store"
        hidden.touch()
        normal = self.date_dir / "normal.xlsx"
        normal.touch()

        new_files, _ = scheduler.get_new_files(self.test_dir, {})

        file_names = [f.name for f in new_files]
        self.assertNotIn(".DS_Store", file_names)
        self.assertIn("normal.xlsx", file_names)

    def test_group_files_by_brand(self):
        """브랜드별 그룹화 테스트"""
        # 원래 DATA_DIR 기준으로 테스트
        original_data_dir = scheduler.DATA_DIR
        scheduler.DATA_DIR = self.test_dir

        try:
            file1 = self.date_dir / "file1.xlsx"
            file1.touch()
            file2 = self.date_dir / "file2.xlsx"
            file2.touch()

            brands = scheduler.group_files_by_brand([file1, file2])
            self.assertIn("TestBrand", brands)
            self.assertEqual(len(brands["TestBrand"]), 2)
        finally:
            scheduler.DATA_DIR = original_data_dir

    def test_processed_files_save_load(self):
        """처리 이력 저장/로드 테스트"""
        test_data = {"테스트/경로/파일.xlsx": 1234567890.0}
        original_db = scheduler.PROCESSED_FILES_DB
        scheduler.PROCESSED_FILES_DB = self.test_dir / "test_processed.json"

        try:
            scheduler.save_processed_files(test_data)
            loaded = scheduler.load_processed_files()
            self.assertEqual(loaded, test_data)
        finally:
            scheduler.PROCESSED_FILES_DB = original_db

if __name__ == "__main__":
    unittest.main()
