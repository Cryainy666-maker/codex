import os
import re

import pyJianYingDraft as draft
from utils.formatters import get_default_drafts_root


class JyProjectBase:
    """
    Core project lifecycle wrapper:
    - draft creation/loading
    - safe path handling
    - timeline audit helpers
    """

    def __init__(
        self,
        project_name: str,
        width: int = 1920,
        height: int = 1080,
        drafts_root: str = None,
        overwrite: bool = False,
        script_instance=None,
        *,
        create_only: bool = False,
    ):
        self.root = os.path.abspath(drafts_root or get_default_drafts_root())
        if not os.path.exists(self.root):
            try:
                os.makedirs(self.root)
            except Exception:
                pass

        print(f"Project Root: {self.root}")

        self.df = draft.DraftFolder(self.root)
        self.name = self._sanitize_project_name(project_name)
        self.draft_dir = self._safe_join_root(self.name)
        self._internal_colors = []
        self._cloud_audio_patches = {}
        self._cloud_text_patches = {}

        self._explicit_res = width != 1920 or height != 1080
        self._first_video_resolved = False
        self._cloud_manager = None

        if script_instance:
            self.script = script_instance
            self._explicit_res = True
            return

        if create_only and overwrite:
            raise ValueError("create_only and overwrite cannot be used together")
        exists = os.path.lexists(self.draft_dir)
        if exists:
            if create_only:
                raise FileExistsError(f"Draft already exists: {self.draft_dir}")
            project_path = os.path.normcase(os.path.realpath(self.draft_dir))
            expected_path = os.path.normcase(os.path.join(os.path.realpath(self.root), self.name))
            if project_path != expected_path or not os.path.isdir(self.draft_dir):
                raise ValueError(f"Draft path is not a regular project directory: {self.draft_dir}")
            if not overwrite:
                content_names = ("draft_info.json", "draft_content.json")
                if not any(os.path.isfile(os.path.join(self.draft_dir, name)) for name in content_names) or not os.path.isfile(
                    os.path.join(self.draft_dir, "draft_meta_info.json")
                ):
                    raise FileNotFoundError(f"Existing draft is missing required JSON files: {self.draft_dir}")
                print(f"Loading existing project: {self.name}")
                self.script = self.df.load_template(self.name)
                return

        print(f"Creating new project: {self.name}")
        allow_replace = overwrite is True and exists
        self.script = self.df.create_draft(self.name, width, height, allow_replace=allow_replace)

    def get_track_duration(self, track_name: str) -> int:
        tracks = self.script.tracks
        iterator = (
            tracks.values()
            if isinstance(tracks, dict)
            else (tracks if isinstance(tracks, list) else [])
        )
        for track in iterator:
            if hasattr(track, "name") and getattr(track, "name") == track_name:
                max_end = 0
                for seg in track.segments:
                    end = seg.target_timerange.start + seg.target_timerange.duration
                    if end > max_end:
                        max_end = end
                return max_end
        return 0

    @property
    def cloud_manager(self):
        if self._cloud_manager is None:
            from cloud_manager import CloudManager

            self._cloud_manager = CloudManager()
        return self._cloud_manager

    def audit_timeline(self, track_details):
        issues_found = False
        mat_start_counts = {}
        for td in track_details:
            if td["type"] in ["video", "audio"]:
                for seg in td["segments"]:
                    path = seg.get("path", "")
                    src_start = seg.get("src_start_us", 0)
                    if path:
                        key = f"{path}@{src_start}"
                        mat_start_counts[key] = mat_start_counts.get(key, 0) + 1

        for key, count in mat_start_counts.items():
            if count > 5:
                issues_found = True
                path, start_us = key.rsplit("@", 1)
                start_sec = int(start_us) / 1_000_000
                print(
                    f"[AUDIT WARNING] High repetition detected: "
                    f"'{os.path.basename(path)}' from {start_sec}s repeated {count} times."
                )

        if issues_found:
            print("Timeline Audit highlighted potential duplication issues.")

    def _sanitize_project_name(self, name: str) -> str:
        cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", str(name)).strip().strip(".")
        cleaned = re.sub(r"\s+", " ", cleaned)
        while ".." in cleaned:
            cleaned = cleaned.replace("..", "_")
        if not cleaned:
            raise ValueError("Invalid project_name: empty after sanitization.")
        if cleaned != name:
            print(f"[warn] project_name sanitized: '{name}' -> '{cleaned}'")
        return cleaned

    def _safe_join_root(self, *parts: str) -> str:
        target = os.path.abspath(os.path.normpath(os.path.join(self.root, *parts)))
        if os.path.commonpath([self.root, target]) != self.root:
            raise ValueError(f"Unsafe path detected: {target}")
        return target

