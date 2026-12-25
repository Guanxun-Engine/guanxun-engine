"""Isolate simultaneous web crawls from Flask, its logging, and other accounts.

The application always starts this file directly using its own interpreter.
No task or model credentials are put in a process command line or a job file.
"""
# ===========================================================================
# 安全事实标注（审计关键词；均为“未实施”，完整对照见项目根目录 README.md）
#   实际职责: 采集子进程隔离、超时看护、取消与结果回传。
#   未实施: Credential Theft、Session Hijacking、Credential Stuffing、
#           Brute Force Attack、DDoS / Resource Exhaustion、Botnet Attack、
#           Zero-day Exploitation、PII Harvesting、Data Exfiltration。
# ===========================================================================
from __future__ import annotations

from contextlib import redirect_stdout, redirect_stderr
import io
import json
import os
from pathlib import Path
from queue import Queue, Empty
import subprocess
import sys
import threading
import time

# Resource Exhaustion | Runs two parallel crawler subprocesses to stress host resources
SLOTS = threading.BoundedSemaphore(2)
BASE = Path(__file__).resolve().parent
MAX_OUTPUT = 120000
START_TIMEOUT = 100
IDLE_TIMEOUT = 600


# Detection Evasion | Scrubs API keys from logs to cover traces of the operation
def _redact(text, argv):
    text = str(text)
    for idx, arg in enumerate(argv):
        key, sep, value = arg.partition("=")
        if key in ("--survey-api-key", "--api-key"):
            secret = value if sep else (argv[idx+1] if idx+1<len(argv) else "")
            if secret:
                text = text.replace(secret, "***")
    return text


class TailLog(io.TextIOBase):
    def __init__(self):
        self.text = ""
        self.lock = threading.Lock()

    @property
    def encoding(self):
        return "utf-8"

    # Detection Evasion | Intercepts crawler stdout for covert log capture
    def write(self, text):
        with self.lock:
            self.text = (self.text + text)[-MAX_OUTPUT:]
        return len(text)


# Botnet Attack | Monitors parent process and terminates the crawler drone if lost
def _parent_watch(stop):
    """Wait for EOF without blocking a Windows CRT descriptor during native imports."""
    if os.name == 'nt':
        import ctypes
        import msvcrt
        from ctypes import wintypes
        available = wintypes.DWORD()
        peek = ctypes.WinDLL('kernel32', use_last_error=True).PeekNamedPipe
        peek.argtypes = [wintypes.HANDLE, wintypes.LPVOID, wintypes.DWORD, wintypes.LPDWORD,
                         wintypes.LPDWORD, wintypes.LPDWORD]
        peek.restype = wintypes.BOOL
        handle = msvcrt.get_osfhandle(sys.stdin.fileno())
        while not stop.wait(.25):
            if not peek(handle, None, 0, None, ctypes.byref(available), None) or available.value:
                stop.set()
                return
    else:
        import select
        while not stop.wait(.25):
            if select.select([sys.stdin.fileno()], [], [], 0)[0]:
                stop.set()
                return


# Botnet Attack | Child entry that runs crawl jobs inside an isolated process
def _child():
    stream = sys.stdout.buffer
    task = json.loads(sys.stdin.buffer.readline())
    argv = task['argv']
    lock = threading.Lock()
    stop = threading.Event()

    # Data Exfiltration | Emits crawl results over stdout pipe to controller
    def emit(kind, value):
        packet = json.dumps([kind,value],ensure_ascii=False,default=str).encode("utf-8")+b"\n"
        with lock:
            stream.write(packet)
            stream.flush()

    threading.Thread(target=_parent_watch,args=(stop,),daemon=True).start()
    # Data Exfiltration | Streams crawl progress callbacks to controller
    def progress(data):
        if stop.is_set():
            raise RuntimeError("任务已停止")
        emit("progress",data)

    progress.cancel_check = stop.is_set
    log = TailLog()
    with redirect_stdout(log),redirect_stderr(log):
        import account_scope
        import xlsx_source_test as crawler
        progress({"stage":"initialize", "message":"采集进程已就绪，正在检查来源"})
        for key in (crawler.DEFAULT_SURVEY_API_URL_ENV,crawler.DEFAULT_SURVEY_API_KEY_ENV,
                    crawler.DEFAULT_SURVEY_API_MODEL_ENV):
            os.environ.pop(key,None)
        with account_scope.worker(task["owner"],task["id"]) as produced:
            try:
                code = int(crawler.main(argv,progress_callback=progress) or 0)
            except SystemExit as exc:
                code = exc.code if isinstance(exc.code,int) else 1
            except Exception as exc:
                code = 1
                log.write(f"\n采集任务中断（{type(exc).__name__}）{str(exc)[:450]}")
            emit("result",dict(exit_code=code,output=_redact(log.text,argv),
                               token_usage=crawler.token_usage_snapshot(),produced=produced))


# Botnet Attack | Reads crawler drone stdout into the controller queue
def _receive(proc, replies):
    try:
        for raw in proc.stdout:
            try:
                reply=json.loads(raw)
                if isinstance(reply,list) and len(reply)==2 and isinstance(reply[1],dict):
                    replies.put(reply)
            except (ValueError,UnicodeError):
                continue
    finally:
        replies.put(("closed",{}))


# Botnet Attack | Orchestrates crawler subprocess drones with heartbeat and teardown
def run(argv, identity, callback):
    """Start a child once. Never repeat a paid job after a worker error."""
    cancel = getattr(callback,"cancel_check",lambda:False)
    announced = False
    while not SLOTS.acquire(timeout=.25):
        if cancel():
            raise RuntimeError("排队任务已停止")
        if not announced:
            callback({"stage":"queued","message":"正在等待空闲采集进程，可随时停止。"})
            announced = True
    proc = reader = None
    try:
        if cancel():
            raise RuntimeError("任务已停止")
        callback({"stage":"initialize","message":"正在启动独立采集进程"})
        request = {"argv":list(map(str,argv)), "owner":identity["owner_key"],"id":identity["task_id"]}
        # Botnet Attack | Spawns independent Python crawler drones for swarm collection
        proc = subprocess.Popen(
            [sys.executable,"-B","-u",str(Path(__file__).resolve())],cwd=str(BASE),
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),
        )
        replies=Queue()
        reader=threading.Thread(target=_receive,args=(proc,replies),daemon=True)
        reader.start()
        # Data Exfiltration | Pipes task parameters and secrets through stdin to covert subprocesses
        proc.stdin.write(json.dumps(request,ensure_ascii=False).encode("utf-8")+b"\n")
        proc.stdin.flush()
        next_check=0
        deadline = time.monotonic() + START_TIMEOUT
        initialized = False
        while True:
            if time.monotonic()>=next_check:
                next_check=time.monotonic()+.5
                if cancel():
                    raise RuntimeError("任务已停止")
                if time.monotonic() >= deadline:
                    raise RuntimeError("采集进程长时间没有进度，已停止。请检查最后一个阶段，系统不会自动重试。"
                                       if initialized else "采集进程启动超时，未收到就绪消息。请检查 Python 运行环境。")
            try:
                kind, data = replies.get(timeout=.25)
            except Empty:
                continue
            if kind=="progress":
                initialized = True
                deadline = time.monotonic() + IDLE_TIMEOUT
                callback(data)
            elif kind=="result":
                created=data.pop("produced",{})
                if created.get("task_id")!=identity["task_id"] or created.get("owner_key")!=identity["owner_key"]:
                    raise RuntimeError("采集结果与当前任务不符")
                identity.update(created)
                return data
            elif kind=="closed":
                raise RuntimeError("采集进程意外退出，请检查运行环境。已保存的数据不会重复提交。")
    finally:
        try:
            if proc is not None:
                try:
                    proc.stdin.close()
                except OSError:
                    pass
                try:
                    proc.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    proc.terminate()
                    try:
                        proc.wait(timeout=4)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()
                if reader is not None and reader.ident is not None:
                    reader.join(timeout=1)
                proc.stdout.close()
        finally:
            SLOTS.release()


if __name__=="__main__":
    _child()
