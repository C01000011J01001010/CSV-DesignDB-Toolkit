import os
import time
from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer
from utils import is_disabled_path
from core.converter import convert_xlsx_file

class WatcherHandler(FileSystemEventHandler):
    def __init__(self, log_callback):
        super().__init__()
        self.log_callback = log_callback
        self.last_processed = {}

    def on_created(self, event):
        if not event.is_directory:
            self._handle_filepath(event.src_path)

    def on_modified(self, event):
        if not event.is_directory:
            self._handle_filepath(event.src_path)

    def on_moved(self, event):
        # Excel의 원자적 저장(임시 파일 작성 -> 원본 .xlsx로 Rename 교체) 감지
        if not event.is_directory:
            self._handle_filepath(event.dest_path)

    def _handle_filepath(self, filepath):
        if not filepath:
            return
        filename = os.path.basename(filepath)

        if is_disabled_path(filepath):
            return

        if not (filepath.lower().endswith('.xlsx') and not filename.startswith('~$')):
            return

        if not os.path.isfile(filepath):
            return

        norm_key = os.path.normcase(os.path.abspath(filepath))
        current_time = time.time()
        if norm_key in self.last_processed:
            if current_time - self.last_processed[norm_key] < 1.5:
                return

        self.log_callback(f"👀 [자동 감지] {filename} 변환 중...")

        # Excel이 저장 직후 파일 잠금(Lock)을 완전히 해제할 때까지 짧게 대기하며 재시도
        max_retries = 5
        retry_delays = [0.15, 0.25, 0.25, 0.25, 0.35]
        success = False
        result = ""

        for attempt in range(max_retries):
            time.sleep(retry_delays[attempt])
            if not os.path.isfile(filepath):
                continue
            success, result = convert_xlsx_file(filepath)
            if success:
                break

        if success:
            # 변환에 성공했을 때만 디바운스 쿨다운 기록 (실패 시 후속 이벤트 차단 방지)
            self.last_processed[norm_key] = time.time()
            self.log_callback(f"✅ [감지 변환 완료] {os.path.basename(result)}\n")
        else:
            self.log_callback(f"❌ [감지 변환 실패] {filename}: {result}\n")

class PipelineWatcher:
    def __init__(self, log_callback):
        self.observer = None
        self.is_watching = False
        self.log_callback = log_callback

    def start(self, target_dir, recursive):
        if self.is_watching: return
        event_handler = WatcherHandler(self.log_callback)
        self.observer = Observer()
        self.observer.schedule(event_handler, target_dir, recursive=recursive)
        self.observer.start()
        self.is_watching = True

    def stop(self):
        if self.observer and self.is_watching:
            self.observer.stop()
            self.observer.join()
            self.observer = None
        self.is_watching = False
