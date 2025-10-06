#!/usr/bin/env python
# coding: utf-8
"""
Very small desktop GUI to interact with the Orchestrator-Service.

Dependencies
------------
pip install requests
(Everything else is in the Python std-lib.)
"""

import os
import queue
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Optional

import requests

DEFAULT_BASE_URL = os.getenv("ORCHESTRATOR_URL", "http://localhost:8010")


# ────────────────────────────  Worker thread helpers  ─────────────────────────
def _upload_file(
    base_url: str,
    filepath: str,
    status_queue: "queue.Queue[str]",
):
    """
    POST /documents and then poll /documents/{job_id} until done/failed.
    """
    try:
        status_queue.put("Uploading …")
        with open(filepath, "rb") as fh:
            fname = os.path.basename(filepath)
            resp = requests.post(
                f"{base_url}/documents",
                files={"file": (fname, fh, "application/octet-stream")},
                timeout=60,
            )
        resp.raise_for_status()
        job_id = resp.json()["job_id"]
        status_queue.put(f"Queued (job_id={job_id[:8]}…)")

        # Poll every 3 s
        while True:
            time.sleep(3)
            poll = requests.get(f"{base_url}/documents/{job_id}", timeout=30)
            poll.raise_for_status()
            info = poll.json()
            if info["status"] == "done":
                status_queue.put("✅ Done – document ingested")
                break
            if info["status"] == "failed":
                status_queue.put(f"❌ Failed: {info.get('error','')}")
                break
            status_queue.put(f"… {info['status']} …")
    except Exception as exc:
        status_queue.put(f"❌ Error: {exc}")


def _ask_question(
    base_url: str,
    question: str,
    answer_queue: "queue.Queue[str]",
):
    """
    GET /query?question=…  and return answer text.
    """
    try:
        resp = requests.get(f"{base_url}/query", params={"question": question}, timeout=120)
        resp.raise_for_status()
        answer_queue.put(resp.json().get("answer", "[no answer key]"))
    except Exception as exc:
        answer_queue.put(f"[Error] {exc}")


# ────────────────────────────────── GUI  ───────────────────────────────────────
class KGClientGUI(tk.Tk):
    def __init__(self):
        super().__init__()

        self.title("Knowledge-Graph Client")
        self.geometry("680x480")

        # --- Orchestrator URL --------------------------------------------------
        url_frame = ttk.Frame(self)
        url_frame.pack(fill="x", padx=10, pady=(10, 2))
        ttk.Label(url_frame, text="Orchestrator base URL:").pack(side="left")
        self.base_url_var = tk.StringVar(value=DEFAULT_BASE_URL)
        ttk.Entry(url_frame, textvariable=self.base_url_var, width=40).pack(side="left", padx=5)

        # === Upload area =======================================================
        up_frame = ttk.LabelFrame(self, text="Upload Document")
        up_frame.pack(fill="x", padx=10, pady=10)

        self.file_path_var = tk.StringVar()
        ttk.Entry(up_frame, textvariable=self.file_path_var, width=50, state="readonly").pack(
            side="left", padx=5, pady=5
        )
        ttk.Button(up_frame, text="Browse …", command=self._browse_file).pack(side="left", padx=5)
        ttk.Button(up_frame, text="Upload", command=self._start_upload).pack(side="left", padx=5)

        self.up_status_var = tk.StringVar(value="Idle")
        ttk.Label(up_frame, textvariable=self.up_status_var).pack(side="left", padx=10)

        # === Query area ========================================================
        query_frame = ttk.LabelFrame(self, text="Ask the Knowledge Graph")
        query_frame.pack(fill="both", expand=True, padx=10, pady=10)

        q_row = ttk.Frame(query_frame)
        q_row.pack(fill="x", pady=5)
        self.question_var = tk.StringVar()
        ttk.Entry(q_row, textvariable=self.question_var, width=60).pack(side="left", padx=5, fill="x", expand=True)
        ttk.Button(q_row, text="Ask", command=self._start_query).pack(side="left", padx=5)

        self.answer_text = tk.Text(query_frame, wrap="word", height=12)
        self.answer_text.pack(fill="both", expand=True, padx=5, pady=5)

        # queues for thread->GUI communication
        self._status_queue: "queue.Queue[str]" = queue.Queue()
        self._answer_queue: "queue.Queue[str]" = queue.Queue()

        # check queues periodically
        self.after(200, self._check_queues)

    # --------------------------------------------------------------------------
    def _browse_file(self):
        fname = filedialog.askopenfilename(
            filetypes=[
                ("PDF / DOCX / TXT", "*.pdf *.docx *.txt"),
                ("All files", "*.*"),
            ]
        )
        if fname:
            self.file_path_var.set(fname)

    def _start_upload(self):
        filepath = self.file_path_var.get()
        if not filepath:
            messagebox.showwarning("No file", "Please choose a document first.")
            return
        # start worker thread
        t = threading.Thread(
            target=_upload_file,
            args=(self.base_url_var.get(), filepath, self._status_queue),
            daemon=True,
        )
        t.start()

    def _start_query(self):
        q = self.question_var.get().strip()
        if not q:
            messagebox.showwarning("No question", "Enter a question first.")
            return
        self.answer_text.delete("1.0", "end")
        self.answer_text.insert("end", "Querying …")
        t = threading.Thread(
            target=_ask_question,
            args=(self.base_url_var.get(), q, self._answer_queue),
            daemon=True,
        )
        t.start()

    def _check_queues(self):
        # update upload status
        while not self._status_queue.empty():
            self.up_status_var.set(self._status_queue.get_nowait())
        # update answer box
        while not self._answer_queue.empty():
            answer = self._answer_queue.get_nowait()
            self.answer_text.delete("1.0", "end")
            self.answer_text.insert("end", answer)
        self.after(200, self._check_queues)


# ───────────────────────────── entry-point ────────────────────────────────────
if __name__ == "__main__":
    app = KGClientGUI()
    app.mainloop()

