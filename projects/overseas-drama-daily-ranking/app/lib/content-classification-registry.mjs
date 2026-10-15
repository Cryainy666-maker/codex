// Private reviewed candidate; source inputs and sampled scope recorded in build-result.json.
export const CLASSIFICATION_REGISTRY=Object.freeze({
  "version": "classification-registry-v13-reviewed-publications-20261015",
  "records": [
    {
      "schema_version": "classification-record-v1",
      "id": "scene-classification-dWBDZpVZhSVR0OkpC2HF",
      "policy_version": "ai-photoreal-portrait-narrative-v2",
      "status": "confirmed",
      "subject": {
        "id": "sceneweaver:und:dWBDZpVZhSVR0OkpC2HF",
        "platform": "sceneweaver",
        "work_id": "dWBDZpVZhSVR0OkpC2HF",
        "language": "und",
        "original_title": "Married to the Ice King",
        "media_version": "sceneweaver-public-descriptor-v1:ca9945f2a4fdd64db307f76251883fb1b7f79e810eeb98ea6e5b2dee825b27ab",
        "entry_url": "https://www.sceneweaver.ai/watch/dWBDZpVZhSVR0OkpC2HF",
        "edition": "public_release_unspecified"
      },
      "verified_at": "2026-10-15T07:45:13.799Z",
      "verified_by": "Codex primary + independent partner review",
      "supersedes_ref": null,
      "decisions": {
        "production_method": {
          "value": "ai_generated_core_visuals",
          "status": "confirmed",
          "evidence_refs": [
            "scene-production-dWBDZpVZhSVR0OkpC2HF"
          ]
        },
        "visual_medium": {
          "value": "photoreal_human_style",
          "status": "confirmed",
          "evidence_refs": [
            "scene-playback-dWBDZpVZhSVR0OkpC2HF"
          ]
        },
        "orientation": {
          "value": "portrait",
          "status": "confirmed",
          "evidence_refs": [
            "scene-playback-dWBDZpVZhSVR0OkpC2HF"
          ]
        },
        "narrative_kind": {
          "value": "narrative_drama",
          "status": "confirmed",
          "evidence_refs": [
            "scene-playback-dWBDZpVZhSVR0OkpC2HF"
          ]
        }
      },
      "evidence": [
        {
          "schema_version": "classification-evidence-v1",
          "status": "confirmed",
          "subject": {
            "id": "sceneweaver:und:dWBDZpVZhSVR0OkpC2HF",
            "platform": "sceneweaver",
            "work_id": "dWBDZpVZhSVR0OkpC2HF",
            "language": "und",
            "original_title": "Married to the Ice King",
            "media_version": "sceneweaver-public-descriptor-v1:ca9945f2a4fdd64db307f76251883fb1b7f79e810eeb98ea6e5b2dee825b27ab",
            "entry_url": "https://www.sceneweaver.ai/watch/dWBDZpVZhSVR0OkpC2HF",
            "edition": "public_release_unspecified"
          },
          "observed_at": "2026-10-15T07:23:43.484Z",
          "verified_at": "2026-10-15T07:45:13.799Z",
          "verified_by": "Codex primary + independent partner review",
          "scope": "exact_work_version",
          "id": "scene-production-dWBDZpVZhSVR0OkpC2HF",
          "kind": "production_statement",
          "source_kind": "official_work_publisher",
          "statement_subject": "core_visual_production",
          "production_method": "ai_generated_core_visuals",
          "source_url": "https://www.sceneweaver.ai/originals/married-to-the-ice-king--YfbZqjyvguVBDuMnfOSR",
          "locator": "Flight main / specific show production section; exact declared EP.1 publication membership",
          "excerpt": "Script, cast, design, shots, render — produced end-to-end in the same studio you can use today.",
          "content_sha256": "1eec831cd8416b37a8e5c5bd1064d2fbfad231319769f3c4777dafaa635b1efe",
          "publisher_identity": {
            "publisher_id": "SceneWeaver official studio",
            "source_url": "https://www.sceneweaver.ai/originals/married-to-the-ice-king--YfbZqjyvguVBDuMnfOSR",
            "locator": "Official show production declaration and all declared episode links",
            "excerpt": "This show was made with SceneWeaver.",
            "content_sha256": "1eec831cd8416b37a8e5c5bd1064d2fbfad231319769f3c4777dafaa635b1efe",
            "observed_at": "2026-10-15T07:23:43.484Z"
          },
          "publication_membership": {
            "show_id": "YfbZqjyvguVBDuMnfOSR",
            "show_url": "https://www.sceneweaver.ai/originals/married-to-the-ice-king--YfbZqjyvguVBDuMnfOSR",
            "publication_id": "dWBDZpVZhSVR0OkpC2HF",
            "episode_number": 1,
            "membership_html_sha256": "1eec831cd8416b37a8e5c5bd1064d2fbfad231319769f3c4777dafaa635b1efe"
          }
        },
        {
          "schema_version": "classification-evidence-v2",
          "status": "confirmed",
          "subject": {
            "id": "sceneweaver:und:dWBDZpVZhSVR0OkpC2HF",
            "platform": "sceneweaver",
            "work_id": "dWBDZpVZhSVR0OkpC2HF",
            "language": "und",
            "original_title": "Married to the Ice King",
            "media_version": "sceneweaver-public-descriptor-v1:ca9945f2a4fdd64db307f76251883fb1b7f79e810eeb98ea6e5b2dee825b27ab",
            "entry_url": "https://www.sceneweaver.ai/watch/dWBDZpVZhSVR0OkpC2HF",
            "edition": "public_release_unspecified"
          },
          "observed_at": "2026-10-15T06:50:02.952Z",
          "verified_at": "2026-10-15T07:45:13.799Z",
          "verified_by": "Codex primary + independent partner review",
          "scope": "exact_work_version",
          "id": "scene-playback-dWBDZpVZhSVR0OkpC2HF",
          "kind": "official_playback_review",
          "source_kind": "official_player",
          "review_scope": "actual_main_program",
          "review_method": "sampled_frames",
          "source_url": "https://www.sceneweaver.ai/watch/dWBDZpVZhSVR0OkpC2HF",
          "locator": "Official player actual sample 23.635925s; media URL SHA matched to publication descriptor",
          "excerpt": "Actual official player sample; portrait photoreal human narrative scene. No continuous viewing or audio-language claim.",
          "content_sha256": "0f499c98592ea289c0732b1b184f7dbfea5dc3a4142f522e0223adce9872ef5d",
          "playback": {
            "entry_url": "https://www.sceneweaver.ai/watch/dWBDZpVZhSVR0OkpC2HF",
            "media_version": "sceneweaver-public-descriptor-v1:ca9945f2a4fdd64db307f76251883fb1b7f79e810eeb98ea6e5b2dee825b27ab",
            "edition": "public_release_unspecified",
            "media_reference": {
              "url": "https://storage.googleapis.com/sceneweaver-pro-assets/renders/4diuc9o0fl.mp4",
              "sha256": "746db8d042ff2ec5e7467c220570ea17eba3107c4c6e3ab0207a50d48a3d2d51",
              "hash_kind": "url_string_sha256"
            },
            "duration_seconds": 56.042667,
            "catalogue_declared_duration_seconds": 342,
            "audio_language": "unknown",
            "duration_mismatch_unresolved": true,
            "samples": [
              {
                "at_seconds": 23.635925,
                "frame_sha256": "8aa0eb76725be694b57e51ecea08368b2470f4712ee2a0d8edd0837311238d48",
                "review_sha256": "1f153176889126e02c496b639318c752e4fe68306875db6c1597fba755d658bb",
                "visual_medium": "photoreal_human_style",
                "narrative_kind": "narrative_drama",
                "visual_basis": "Observed photoreal people seated and standing beside a table in a city-view interior at night; no claim of live filming",
                "narrative_basis": "Official exact show synopsis and EP.1 membership plus observed staged character scene support narrative classification; this sample is not a full episode plot review",
                "geometry": {
                  "metadata_status": "not_normally_available",
                  "encoded": null,
                  "metadata": null,
                  "display": {
                    "width": 1080,
                    "height": 1920
                  },
                  "effective": {
                    "width": 405,
                    "height": 720
                  },
                  "player": {
                    "width": 405,
                    "height": 720
                  },
                  "composition": "native_frame",
                  "css_crop": false
                }
              }
            ]
          }
        }
      ]
    },
    {
      "schema_version": "classification-record-v1",
      "id": "scene-classification-AHEWd8FUI9SAdUdAaPbZ",
      "policy_version": "ai-photoreal-portrait-narrative-v2",
      "status": "confirmed",
      "subject": {
        "id": "sceneweaver:und:AHEWd8FUI9SAdUdAaPbZ",
        "platform": "sceneweaver",
        "work_id": "AHEWd8FUI9SAdUdAaPbZ",
        "language": "und",
        "original_title": "Married to the Ice King",
        "media_version": "sceneweaver-public-descriptor-v1:2d8666013c1b5daa7bca3354c396b2d06ad32c6e6594c7101df73c6c146f308d",
        "entry_url": "https://www.sceneweaver.ai/watch/AHEWd8FUI9SAdUdAaPbZ",
        "edition": "public_release_unspecified"
      },
      "verified_at": "2026-10-15T07:45:13.799Z",
      "verified_by": "Codex primary + independent partner review",
      "supersedes_ref": null,
      "decisions": {
        "production_method": {
          "value": "ai_generated_core_visuals",
          "status": "confirmed",
          "evidence_refs": [
            "scene-production-AHEWd8FUI9SAdUdAaPbZ"
          ]
        },
        "visual_medium": {
          "value": "photoreal_human_style",
          "status": "confirmed",
          "evidence_refs": [
            "scene-playback-AHEWd8FUI9SAdUdAaPbZ"
          ]
        },
        "orientation": {
          "value": "portrait",
          "status": "confirmed",
          "evidence_refs": [
            "scene-playback-AHEWd8FUI9SAdUdAaPbZ"
          ]
        },
        "narrative_kind": {
          "value": "narrative_drama",
          "status": "confirmed",
          "evidence_refs": [
            "scene-playback-AHEWd8FUI9SAdUdAaPbZ"
          ]
        }
      },
      "evidence": [
        {
          "schema_version": "classification-evidence-v1",
          "status": "confirmed",
          "subject": {
            "id": "sceneweaver:und:AHEWd8FUI9SAdUdAaPbZ",
            "platform": "sceneweaver",
            "work_id": "AHEWd8FUI9SAdUdAaPbZ",
            "language": "und",
            "original_title": "Married to the Ice King",
            "media_version": "sceneweaver-public-descriptor-v1:2d8666013c1b5daa7bca3354c396b2d06ad32c6e6594c7101df73c6c146f308d",
            "entry_url": "https://www.sceneweaver.ai/watch/AHEWd8FUI9SAdUdAaPbZ",
            "edition": "public_release_unspecified"
          },
          "observed_at": "2026-10-15T07:23:43.484Z",
          "verified_at": "2026-10-15T07:45:13.799Z",
          "verified_by": "Codex primary + independent partner review",
          "scope": "exact_work_version",
          "id": "scene-production-AHEWd8FUI9SAdUdAaPbZ",
          "kind": "production_statement",
          "source_kind": "official_work_publisher",
          "statement_subject": "core_visual_production",
          "production_method": "ai_generated_core_visuals",
          "source_url": "https://www.sceneweaver.ai/originals/married-to-the-ice-king--YfbZqjyvguVBDuMnfOSR",
          "locator": "Flight main / specific show production section; exact declared EP.2 publication membership",
          "excerpt": "Script, cast, design, shots, render — produced end-to-end in the same studio you can use today.",
          "content_sha256": "1eec831cd8416b37a8e5c5bd1064d2fbfad231319769f3c4777dafaa635b1efe",
          "publisher_identity": {
            "publisher_id": "SceneWeaver official studio",
            "source_url": "https://www.sceneweaver.ai/originals/married-to-the-ice-king--YfbZqjyvguVBDuMnfOSR",
            "locator": "Official show production declaration and all declared episode links",
            "excerpt": "This show was made with SceneWeaver.",
            "content_sha256": "1eec831cd8416b37a8e5c5bd1064d2fbfad231319769f3c4777dafaa635b1efe",
            "observed_at": "2026-10-15T07:23:43.484Z"
          },
          "publication_membership": {
            "show_id": "YfbZqjyvguVBDuMnfOSR",
            "show_url": "https://www.sceneweaver.ai/originals/married-to-the-ice-king--YfbZqjyvguVBDuMnfOSR",
            "publication_id": "AHEWd8FUI9SAdUdAaPbZ",
            "episode_number": 2,
            "membership_html_sha256": "1eec831cd8416b37a8e5c5bd1064d2fbfad231319769f3c4777dafaa635b1efe"
          }
        },
        {
          "schema_version": "classification-evidence-v2",
          "status": "confirmed",
          "subject": {
            "id": "sceneweaver:und:AHEWd8FUI9SAdUdAaPbZ",
            "platform": "sceneweaver",
            "work_id": "AHEWd8FUI9SAdUdAaPbZ",
            "language": "und",
            "original_title": "Married to the Ice King",
            "media_version": "sceneweaver-public-descriptor-v1:2d8666013c1b5daa7bca3354c396b2d06ad32c6e6594c7101df73c6c146f308d",
            "entry_url": "https://www.sceneweaver.ai/watch/AHEWd8FUI9SAdUdAaPbZ",
            "edition": "public_release_unspecified"
          },
          "observed_at": "2026-10-15T07:27:28.484Z",
          "verified_at": "2026-10-15T07:45:13.799Z",
          "verified_by": "Codex primary + independent partner review",
          "scope": "exact_work_version",
          "id": "scene-playback-AHEWd8FUI9SAdUdAaPbZ",
          "kind": "official_playback_review",
          "source_kind": "official_player",
          "review_scope": "actual_main_program",
          "review_method": "sampled_frames",
          "source_url": "https://www.sceneweaver.ai/watch/AHEWd8FUI9SAdUdAaPbZ",
          "locator": "Official player actual sample 13.125494s; media URL SHA matched to publication descriptor",
          "excerpt": "Actual official player sample; portrait photoreal human narrative scene. No continuous viewing or audio-language claim.",
          "content_sha256": "e499c661815e836256663dbfd519b08530820d57d98f8551b18a32e532f323bf",
          "playback": {
            "entry_url": "https://www.sceneweaver.ai/watch/AHEWd8FUI9SAdUdAaPbZ",
            "media_version": "sceneweaver-public-descriptor-v1:2d8666013c1b5daa7bca3354c396b2d06ad32c6e6594c7101df73c6c146f308d",
            "edition": "public_release_unspecified",
            "media_reference": {
              "url": "https://storage.googleapis.com/sceneweaver-pro-assets/renders/pzbcin1m2s.mp4",
              "sha256": "fc00493065e2e90a47be2fc11baaeecefde20f8ecf054a3bc839e8721b26888f",
              "hash_kind": "url_string_sha256"
            },
            "duration_seconds": 40.042667,
            "catalogue_declared_duration_seconds": 277,
            "audio_language": "unknown",
            "duration_mismatch_unresolved": true,
            "samples": [
              {
                "at_seconds": 13.125494,
                "frame_sha256": "f9238e35636270980d9417fa8af176ddea149cd48d26043dd2274fd9742f70b5",
                "review_sha256": "0d82907f0150ee13bd2771b8ee51ff4c214c7168b9aed815fdc241dbf1170aa8",
                "visual_medium": "photoreal_human_style",
                "narrative_kind": "narrative_drama",
                "visual_basis": "Observed photoreal man and woman in a dramatic close interaction and interior",
                "narrative_basis": "Official exact show synopsis and EP.2 membership plus observed staged character scene support narrative classification; this sample is not a full episode plot review",
                "geometry": {
                  "metadata_status": "not_normally_available",
                  "encoded": null,
                  "metadata": null,
                  "display": {
                    "width": 1080,
                    "height": 1920
                  },
                  "effective": {
                    "width": 405,
                    "height": 720
                  },
                  "player": {
                    "width": 405,
                    "height": 720
                  },
                  "composition": "native_frame",
                  "css_crop": false
                }
              }
            ]
          }
        }
      ]
    },
    {
      "schema_version": "classification-record-v1",
      "id": "scene-classification-azOpKJJ9aHHsZ6iptRUK",
      "policy_version": "ai-photoreal-portrait-narrative-v2",
      "status": "confirmed",
      "subject": {
        "id": "sceneweaver:und:azOpKJJ9aHHsZ6iptRUK",
        "platform": "sceneweaver",
        "work_id": "azOpKJJ9aHHsZ6iptRUK",
        "language": "und",
        "original_title": "Married to the Ice King",
        "media_version": "sceneweaver-public-descriptor-v1:7c3692151b13cc1c23fa03f1f090a573afa5a472884cf68d4fc5b69e38f3d6f6",
        "entry_url": "https://www.sceneweaver.ai/watch/azOpKJJ9aHHsZ6iptRUK",
        "edition": "public_release_unspecified"
      },
      "verified_at": "2026-10-15T07:45:13.799Z",
      "verified_by": "Codex primary + independent partner review",
      "supersedes_ref": null,
      "decisions": {
        "production_method": {
          "value": "ai_generated_core_visuals",
          "status": "confirmed",
          "evidence_refs": [
            "scene-production-azOpKJJ9aHHsZ6iptRUK"
          ]
        },
        "visual_medium": {
          "value": "photoreal_human_style",
          "status": "confirmed",
          "evidence_refs": [
            "scene-playback-azOpKJJ9aHHsZ6iptRUK"
          ]
        },
        "orientation": {
          "value": "portrait",
          "status": "confirmed",
          "evidence_refs": [
            "scene-playback-azOpKJJ9aHHsZ6iptRUK"
          ]
        },
        "narrative_kind": {
          "value": "narrative_drama",
          "status": "confirmed",
          "evidence_refs": [
            "scene-playback-azOpKJJ9aHHsZ6iptRUK"
          ]
        }
      },
      "evidence": [
        {
          "schema_version": "classification-evidence-v1",
          "status": "confirmed",
          "subject": {
            "id": "sceneweaver:und:azOpKJJ9aHHsZ6iptRUK",
            "platform": "sceneweaver",
            "work_id": "azOpKJJ9aHHsZ6iptRUK",
            "language": "und",
            "original_title": "Married to the Ice King",
            "media_version": "sceneweaver-public-descriptor-v1:7c3692151b13cc1c23fa03f1f090a573afa5a472884cf68d4fc5b69e38f3d6f6",
            "entry_url": "https://www.sceneweaver.ai/watch/azOpKJJ9aHHsZ6iptRUK",
            "edition": "public_release_unspecified"
          },
          "observed_at": "2026-10-15T07:23:43.484Z",
          "verified_at": "2026-10-15T07:45:13.799Z",
          "verified_by": "Codex primary + independent partner review",
          "scope": "exact_work_version",
          "id": "scene-production-azOpKJJ9aHHsZ6iptRUK",
          "kind": "production_statement",
          "source_kind": "official_work_publisher",
          "statement_subject": "core_visual_production",
          "production_method": "ai_generated_core_visuals",
          "source_url": "https://www.sceneweaver.ai/originals/married-to-the-ice-king--YfbZqjyvguVBDuMnfOSR",
          "locator": "Flight main / specific show production section; exact declared EP.3 publication membership",
          "excerpt": "Script, cast, design, shots, render — produced end-to-end in the same studio you can use today.",
          "content_sha256": "1eec831cd8416b37a8e5c5bd1064d2fbfad231319769f3c4777dafaa635b1efe",
          "publisher_identity": {
            "publisher_id": "SceneWeaver official studio",
            "source_url": "https://www.sceneweaver.ai/originals/married-to-the-ice-king--YfbZqjyvguVBDuMnfOSR",
            "locator": "Official show production declaration and all declared episode links",
            "excerpt": "This show was made with SceneWeaver.",
            "content_sha256": "1eec831cd8416b37a8e5c5bd1064d2fbfad231319769f3c4777dafaa635b1efe",
            "observed_at": "2026-10-15T07:23:43.484Z"
          },
          "publication_membership": {
            "show_id": "YfbZqjyvguVBDuMnfOSR",
            "show_url": "https://www.sceneweaver.ai/originals/married-to-the-ice-king--YfbZqjyvguVBDuMnfOSR",
            "publication_id": "azOpKJJ9aHHsZ6iptRUK",
            "episode_number": 3,
            "membership_html_sha256": "1eec831cd8416b37a8e5c5bd1064d2fbfad231319769f3c4777dafaa635b1efe"
          }
        },
        {
          "schema_version": "classification-evidence-v2",
          "status": "confirmed",
          "subject": {
            "id": "sceneweaver:und:azOpKJJ9aHHsZ6iptRUK",
            "platform": "sceneweaver",
            "work_id": "azOpKJJ9aHHsZ6iptRUK",
            "language": "und",
            "original_title": "Married to the Ice King",
            "media_version": "sceneweaver-public-descriptor-v1:7c3692151b13cc1c23fa03f1f090a573afa5a472884cf68d4fc5b69e38f3d6f6",
            "entry_url": "https://www.sceneweaver.ai/watch/azOpKJJ9aHHsZ6iptRUK",
            "edition": "public_release_unspecified"
          },
          "observed_at": "2026-10-15T07:33:48.466Z",
          "verified_at": "2026-10-15T07:45:13.799Z",
          "verified_by": "Codex primary + independent partner review",
          "scope": "exact_work_version",
          "id": "scene-playback-azOpKJJ9aHHsZ6iptRUK",
          "kind": "official_playback_review",
          "source_kind": "official_player",
          "review_scope": "actual_main_program",
          "review_method": "sampled_frames",
          "source_url": "https://www.sceneweaver.ai/watch/azOpKJJ9aHHsZ6iptRUK",
          "locator": "Official player actual sample 13.947583s; media URL SHA matched to publication descriptor",
          "excerpt": "Actual official player sample; portrait photoreal human narrative scene. No continuous viewing or audio-language claim.",
          "content_sha256": "abf9806528eef077cefd03f17498c7229515ba75328a9aba09507b316e295d65",
          "playback": {
            "entry_url": "https://www.sceneweaver.ai/watch/azOpKJJ9aHHsZ6iptRUK",
            "media_version": "sceneweaver-public-descriptor-v1:7c3692151b13cc1c23fa03f1f090a573afa5a472884cf68d4fc5b69e38f3d6f6",
            "edition": "public_release_unspecified",
            "media_reference": {
              "url": "https://storage.googleapis.com/sceneweaver-pro-assets/renders/2i8mqkttog.mp4",
              "sha256": "4618371a6dea8ed8d75462c58e198b1b13c21859381a19174f9eb07d85d78601",
              "hash_kind": "url_string_sha256"
            },
            "duration_seconds": 48.042667,
            "catalogue_declared_duration_seconds": 298,
            "audio_language": "unknown",
            "duration_mismatch_unresolved": true,
            "samples": [
              {
                "at_seconds": 13.947583,
                "frame_sha256": "1a31c395c5f85a9700db9f4a29ee912026f1b4ed6aeeee791399b4af859e19aa",
                "review_sha256": "95d01537a0ff0292c5643536a05221e5918651c943d6e440fb92d539186f065a",
                "visual_medium": "photoreal_human_style",
                "narrative_kind": "narrative_drama",
                "visual_basis": "Observed two photoreal women facing each other with an envelope/bag in a night interior",
                "narrative_basis": "Official exact show synopsis and EP.3 membership plus observed staged character scene support narrative classification; this sample is not a full episode plot review",
                "geometry": {
                  "metadata_status": "not_normally_available",
                  "encoded": null,
                  "metadata": null,
                  "display": {
                    "width": 1080,
                    "height": 1920
                  },
                  "effective": {
                    "width": 405,
                    "height": 720
                  },
                  "player": {
                    "width": 405,
                    "height": 720
                  },
                  "composition": "native_frame",
                  "css_crop": false
                }
              }
            ]
          }
        }
      ]
    },
    {
      "schema_version": "classification-record-v1",
      "id": "scene-classification-3xb2NCAi5v1FihILNa0R",
      "policy_version": "ai-photoreal-portrait-narrative-v2",
      "status": "confirmed",
      "subject": {
        "id": "sceneweaver:und:3xb2NCAi5v1FihILNa0R",
        "platform": "sceneweaver",
        "work_id": "3xb2NCAi5v1FihILNa0R",
        "language": "und",
        "original_title": "A small-town barista starts receiving tips that",
        "media_version": "sceneweaver-public-descriptor-v1:d5e3eb475198bb22881827f9690f4a55d8606e0e18f393f0353298f5cd08fab4",
        "entry_url": "https://www.sceneweaver.ai/watch/3xb2NCAi5v1FihILNa0R",
        "edition": "public_release_unspecified"
      },
      "verified_at": "2026-10-15T11:55:07.810Z",
      "verified_by": "/root + /root/v13_media_review",
      "supersedes_ref": null,
      "decisions": {
        "production_method": {
          "value": "ai_generated_core_visuals",
          "status": "confirmed",
          "evidence_refs": [
            "scene-production-3xb2NCAi5v1FihILNa0R"
          ]
        },
        "visual_medium": {
          "value": "photoreal_human_style",
          "status": "confirmed",
          "evidence_refs": [
            "scene-playback-3xb2NCAi5v1FihILNa0R"
          ]
        },
        "orientation": {
          "value": "portrait",
          "status": "confirmed",
          "evidence_refs": [
            "scene-playback-3xb2NCAi5v1FihILNa0R"
          ]
        },
        "narrative_kind": {
          "value": "narrative_drama",
          "status": "confirmed",
          "evidence_refs": [
            "scene-playback-3xb2NCAi5v1FihILNa0R"
          ]
        }
      },
      "evidence": [
        {
          "schema_version": "classification-evidence-v1",
          "status": "confirmed",
          "subject": {
            "id": "sceneweaver:und:3xb2NCAi5v1FihILNa0R",
            "platform": "sceneweaver",
            "work_id": "3xb2NCAi5v1FihILNa0R",
            "language": "und",
            "original_title": "A small-town barista starts receiving tips that",
            "media_version": "sceneweaver-public-descriptor-v1:d5e3eb475198bb22881827f9690f4a55d8606e0e18f393f0353298f5cd08fab4",
            "entry_url": "https://www.sceneweaver.ai/watch/3xb2NCAi5v1FihILNa0R",
            "edition": "public_release_unspecified"
          },
          "verified_at": "2026-10-15T11:55:07.810Z",
          "verified_by": "/root + /root/v13_media_review",
          "scope": "exact_work_version",
          "id": "scene-production-3xb2NCAi5v1FihILNa0R",
          "kind": "production_statement",
          "source_kind": "official_work_publisher",
          "statement_subject": "core_visual_production",
          "production_method": "ai_generated_core_visuals",
          "source_url": "https://www.sceneweaver.ai/originals/tips-of-tomorrow--3LpgKsP0Uou5bsFT940f",
          "locator": "Flight main / specific show production section; declared EP.1 membership",
          "excerpt": "Script, cast, design, shots, render — produced end-to-end in the same studio you can use today.",
          "content_sha256": "57343b6c0acc053050888ddfb88fafb55768a56dcc4238bc1d8be38136fdd3f8",
          "source_original_sha256": "57343b6c0acc053050888ddfb88fafb55768a56dcc4238bc1d8be38136fdd3f8",
          "observed_at": "2026-10-15T11:28:48.416Z",
          "publisher_identity": {
            "publisher_id": "SceneWeaver official studio",
            "source_url": "https://www.sceneweaver.ai/originals/tips-of-tomorrow--3LpgKsP0Uou5bsFT940f",
            "locator": "Exact official work production declaration",
            "excerpt": "This show was made with SceneWeaver.",
            "content_sha256": "57343b6c0acc053050888ddfb88fafb55768a56dcc4238bc1d8be38136fdd3f8",
            "observed_at": "2026-10-15T11:28:48.416Z"
          },
          "publication_membership": {
            "show_id": "3LpgKsP0Uou5bsFT940f",
            "show_url": "https://www.sceneweaver.ai/originals/tips-of-tomorrow--3LpgKsP0Uou5bsFT940f",
            "publication_id": "3xb2NCAi5v1FihILNa0R",
            "episode_number": 1,
            "membership_html_sha256": "57343b6c0acc053050888ddfb88fafb55768a56dcc4238bc1d8be38136fdd3f8"
          }
        },
        {
          "schema_version": "classification-evidence-v2",
          "status": "confirmed",
          "subject": {
            "id": "sceneweaver:und:3xb2NCAi5v1FihILNa0R",
            "platform": "sceneweaver",
            "work_id": "3xb2NCAi5v1FihILNa0R",
            "language": "und",
            "original_title": "A small-town barista starts receiving tips that",
            "media_version": "sceneweaver-public-descriptor-v1:d5e3eb475198bb22881827f9690f4a55d8606e0e18f393f0353298f5cd08fab4",
            "entry_url": "https://www.sceneweaver.ai/watch/3xb2NCAi5v1FihILNa0R",
            "edition": "public_release_unspecified"
          },
          "verified_at": "2026-10-15T11:55:07.810Z",
          "verified_by": "/root + /root/v13_media_review",
          "scope": "exact_work_version",
          "id": "scene-playback-3xb2NCAi5v1FihILNa0R",
          "kind": "official_playback_review",
          "source_kind": "official_player",
          "review_scope": "actual_main_program",
          "review_method": "sampled_frames",
          "source_url": "https://www.sceneweaver.ai/watch/3xb2NCAi5v1FihILNa0R",
          "locator": "Exact official player sample at 52.239319 seconds; video URI hash equals captured descriptor.video",
          "excerpt": "Sampled official player evidence only; no full episode viewing or audio-language assertion.",
          "content_sha256": "2289210103a627496ba933ea18cb3dc50af261e459309ca5014d747689cc1da8",
          "observed_at": "2026-10-15T11:29:25.782Z",
          "provenance": {
            "watch_html_sha256": "8366e81fc08e478c3e8f34b83c2c2c60f7939ede30d8f6cf11ca602a6410a230",
            "frame_sha256": "94527b2f65b1632f99b982a8486344fa47bf181b30995cc620c00ccd5a2b9f9e",
            "primary_review_sha256": "a7d9671d29aed1cdff95c7258ad390a762dfeb7bcf1a223c5f6c19a774cfad52",
            "partner_review_sha256": "9ed3a303389ddb2609ee9d08a98335645ae3514e28528b30ffec1731249a96e6",
            "combined_review_sha256": "6cdbb1ab3e2049cc7d3bb0a6b227370e2dc036d5d34866c7c5add78875351570",
            "pre_post_consistency": "legacy_absent_not_claimed"
          },
          "playback": {
            "entry_url": "https://www.sceneweaver.ai/watch/3xb2NCAi5v1FihILNa0R",
            "media_version": "sceneweaver-public-descriptor-v1:d5e3eb475198bb22881827f9690f4a55d8606e0e18f393f0353298f5cd08fab4",
            "edition": "public_release_unspecified",
            "media_reference": {
              "url": "https://storage.googleapis.com/sceneweaver-pro-assets/renders/d2yulqb2wc.mp4",
              "sha256": "9311cc453686a7c815c254cc1edcc2b8bf1f2ea9daeb395187261462fb4058ee",
              "hash_kind": "url_string_sha256"
            },
            "duration_seconds": 80.042667,
            "catalogue_declared_duration_seconds": 80,
            "duration_mismatch_unresolved": false,
            "audio_language": "unknown",
            "continuous_playback_review": false,
            "samples": [
              {
                "at_seconds": 52.239319,
                "frame_sha256": "94527b2f65b1632f99b982a8486344fa47bf181b30995cc620c00ccd5a2b9f9e",
                "review_sha256": "6cdbb1ab3e2049cc7d3bb0a6b227370e2dc036d5d34866c7c5add78875351570",
                "visual_medium": "photoreal_human_style",
                "narrative_kind": "narrative_drama",
                "visual_basis": "Actual official-player frame shows a photoreal man acting beside a counter/cupboard in an interior. Independent review: Actual sample shows a realistic human male beside a cupboard/counter, with naturalistic skin, clothing, lighting and room surfaces; no animation style observed.",
                "narrative_basis": "Exact official synopsis describes a barista receiving future headlines and his own obituary; declared episode membership and enacted character scene support sampled narrative classification. Independent review: Official exact show synopsis and declared EP.1 membership, with an enacted character action in the sampled image. This is a sampled narrative classification, not continuous or complete episode viewing.",
                "geometry": {
                  "display": {
                    "width": 1080,
                    "height": 1920
                  },
                  "player": {
                    "height": 720,
                    "width": 405
                  },
                  "effective": {
                    "height": 720,
                    "width": 405
                  },
                  "css_crop": false,
                  "metadata_status": "not_normally_available",
                  "encoded": null,
                  "metadata": null,
                  "note": "videoWidth/videoHeight support natural displayed dimensions. Encoded width, rotation and SAR were not obtained and must not be invented.",
                  "composition": "native_frame"
                }
              }
            ]
          }
        }
      ]
    },
    {
      "schema_version": "classification-record-v1",
      "id": "scene-classification-mJUUgQ3u1TzjHHPpZAMh",
      "policy_version": "ai-photoreal-portrait-narrative-v2",
      "status": "confirmed",
      "subject": {
        "id": "sceneweaver:und:mJUUgQ3u1TzjHHPpZAMh",
        "platform": "sceneweaver",
        "work_id": "mJUUgQ3u1TzjHHPpZAMh",
        "language": "und",
        "original_title": "The Wolf Heir's Secret",
        "media_version": "sceneweaver-public-descriptor-v1:80d308f4a35b44edd5ecdb762817ff7a3cc4bc657b6f7ff3f20ff8179c818460",
        "entry_url": "https://www.sceneweaver.ai/watch/mJUUgQ3u1TzjHHPpZAMh",
        "edition": "public_release_unspecified"
      },
      "verified_at": "2026-10-15T11:55:07.810Z",
      "verified_by": "/root + /root/v13_media_review",
      "supersedes_ref": null,
      "decisions": {
        "production_method": {
          "value": "ai_generated_core_visuals",
          "status": "confirmed",
          "evidence_refs": [
            "scene-production-mJUUgQ3u1TzjHHPpZAMh"
          ]
        },
        "visual_medium": {
          "value": "photoreal_human_style",
          "status": "confirmed",
          "evidence_refs": [
            "scene-playback-mJUUgQ3u1TzjHHPpZAMh"
          ]
        },
        "orientation": {
          "value": "portrait",
          "status": "confirmed",
          "evidence_refs": [
            "scene-playback-mJUUgQ3u1TzjHHPpZAMh"
          ]
        },
        "narrative_kind": {
          "value": "narrative_drama",
          "status": "confirmed",
          "evidence_refs": [
            "scene-playback-mJUUgQ3u1TzjHHPpZAMh"
          ]
        }
      },
      "evidence": [
        {
          "schema_version": "classification-evidence-v1",
          "status": "confirmed",
          "subject": {
            "id": "sceneweaver:und:mJUUgQ3u1TzjHHPpZAMh",
            "platform": "sceneweaver",
            "work_id": "mJUUgQ3u1TzjHHPpZAMh",
            "language": "und",
            "original_title": "The Wolf Heir's Secret",
            "media_version": "sceneweaver-public-descriptor-v1:80d308f4a35b44edd5ecdb762817ff7a3cc4bc657b6f7ff3f20ff8179c818460",
            "entry_url": "https://www.sceneweaver.ai/watch/mJUUgQ3u1TzjHHPpZAMh",
            "edition": "public_release_unspecified"
          },
          "verified_at": "2026-10-15T11:55:07.810Z",
          "verified_by": "/root + /root/v13_media_review",
          "scope": "exact_work_version",
          "id": "scene-production-mJUUgQ3u1TzjHHPpZAMh",
          "kind": "production_statement",
          "source_kind": "official_work_publisher",
          "statement_subject": "core_visual_production",
          "production_method": "ai_generated_core_visuals",
          "source_url": "https://www.sceneweaver.ai/originals/the-wolf-heir-s-secret--ZFyq7AMcm8aIagkybgvf",
          "locator": "Flight main / specific show production section; declared EP.1 membership",
          "excerpt": "Script, cast, design, shots, render — produced end-to-end in the same studio you can use today.",
          "content_sha256": "f1c239c0cf6f4d0837b41637a48eed7b29a9a3303be77833f31c6dda65511799",
          "source_original_sha256": "f1c239c0cf6f4d0837b41637a48eed7b29a9a3303be77833f31c6dda65511799",
          "observed_at": "2026-10-15T11:28:49.460Z",
          "publisher_identity": {
            "publisher_id": "SceneWeaver official studio",
            "source_url": "https://www.sceneweaver.ai/originals/the-wolf-heir-s-secret--ZFyq7AMcm8aIagkybgvf",
            "locator": "Exact official work production declaration",
            "excerpt": "This show was made with SceneWeaver.",
            "content_sha256": "f1c239c0cf6f4d0837b41637a48eed7b29a9a3303be77833f31c6dda65511799",
            "observed_at": "2026-10-15T11:28:49.460Z"
          },
          "publication_membership": {
            "show_id": "ZFyq7AMcm8aIagkybgvf",
            "show_url": "https://www.sceneweaver.ai/originals/the-wolf-heir-s-secret--ZFyq7AMcm8aIagkybgvf",
            "publication_id": "mJUUgQ3u1TzjHHPpZAMh",
            "episode_number": 1,
            "membership_html_sha256": "f1c239c0cf6f4d0837b41637a48eed7b29a9a3303be77833f31c6dda65511799"
          }
        },
        {
          "schema_version": "classification-evidence-v2",
          "status": "confirmed",
          "subject": {
            "id": "sceneweaver:und:mJUUgQ3u1TzjHHPpZAMh",
            "platform": "sceneweaver",
            "work_id": "mJUUgQ3u1TzjHHPpZAMh",
            "language": "und",
            "original_title": "The Wolf Heir's Secret",
            "media_version": "sceneweaver-public-descriptor-v1:80d308f4a35b44edd5ecdb762817ff7a3cc4bc657b6f7ff3f20ff8179c818460",
            "entry_url": "https://www.sceneweaver.ai/watch/mJUUgQ3u1TzjHHPpZAMh",
            "edition": "public_release_unspecified"
          },
          "verified_at": "2026-10-15T11:55:07.810Z",
          "verified_by": "/root + /root/v13_media_review",
          "scope": "exact_work_version",
          "id": "scene-playback-mJUUgQ3u1TzjHHPpZAMh",
          "kind": "official_playback_review",
          "source_kind": "official_player",
          "review_scope": "actual_main_program",
          "review_method": "sampled_frames",
          "source_url": "https://www.sceneweaver.ai/watch/mJUUgQ3u1TzjHHPpZAMh",
          "locator": "Exact official player sample at 11.879575 seconds; video URI hash equals captured descriptor.video",
          "excerpt": "Sampled official player evidence only; no full episode viewing or audio-language assertion.",
          "content_sha256": "a93e6d3f83c33a40b45577007423c156fbe55b9ec74f3b2e01aedc576a70a9a3",
          "observed_at": "2026-10-15T11:30:44.067Z",
          "provenance": {
            "watch_html_sha256": "a7effaab768e2e69bd73a661e95508dd548307284f7a8f8ed9db39912180a74b",
            "frame_sha256": "6511449494cae21b31550a2a7f879b8d0f1d3cb49e8186718c37e866d8efa6c9",
            "primary_review_sha256": "a7d9671d29aed1cdff95c7258ad390a762dfeb7bcf1a223c5f6c19a774cfad52",
            "partner_review_sha256": "9ed3a303389ddb2609ee9d08a98335645ae3514e28528b30ffec1731249a96e6",
            "combined_review_sha256": "47476eb2bfbd10d331c31cdd7cc1f8bd8350364976bd6c1a742f3c6267ae731b",
            "pre_post_consistency": "legacy_absent_not_claimed"
          },
          "playback": {
            "entry_url": "https://www.sceneweaver.ai/watch/mJUUgQ3u1TzjHHPpZAMh",
            "media_version": "sceneweaver-public-descriptor-v1:80d308f4a35b44edd5ecdb762817ff7a3cc4bc657b6f7ff3f20ff8179c818460",
            "edition": "public_release_unspecified",
            "media_reference": {
              "url": "https://storage.googleapis.com/sceneweaver-pro-assets/renders/xkq3liona1.mp4",
              "sha256": "7afcfd11684747aec20b7636db85db70e0e38f2c87211e802083f016115f1db7",
              "hash_kind": "url_string_sha256"
            },
            "duration_seconds": 48.042667,
            "catalogue_declared_duration_seconds": 252,
            "duration_mismatch_unresolved": true,
            "audio_language": "unknown",
            "continuous_playback_review": false,
            "samples": [
              {
                "at_seconds": 11.879575,
                "frame_sha256": "6511449494cae21b31550a2a7f879b8d0f1d3cb49e8186718c37e866d8efa6c9",
                "review_sha256": "47476eb2bfbd10d331c31cdd7cc1f8bd8350364976bd6c1a742f3c6267ae731b",
                "visual_medium": "photoreal_human_style",
                "narrative_kind": "narrative_drama",
                "visual_basis": "Actual sample shows a wounded photoreal man in a room, including face and skin, with a supernatural eye effect. Independent review: Actual sample shows a realistic injured human male reclining by a window, with a supernatural glowing-eye effect; the face, hair, clothing and room are photoreal rather than drawn animation.",
                "narrative_basis": "Exact episode membership and official wounded werewolf-heir/nurse synopsis support this enacted injured-character narrative sample. Independent review: Exact official EP.1 identity and nurse/werewolf-heir synopsis match the staged injured-character scene. No claim of complete episode viewing.",
                "geometry": {
                  "display": {
                    "width": 1080,
                    "height": 1920
                  },
                  "player": {
                    "height": 720,
                    "width": 405
                  },
                  "effective": {
                    "height": 720,
                    "width": 405
                  },
                  "css_crop": false,
                  "metadata_status": "not_normally_available",
                  "encoded": null,
                  "metadata": null,
                  "note": "videoWidth/videoHeight support natural displayed dimensions. Encoded width, rotation and SAR were not obtained and must not be invented.",
                  "composition": "native_frame"
                }
              }
            ]
          }
        }
      ]
    },
    {
      "schema_version": "classification-record-v1",
      "id": "scene-classification-9HSCRlb2uQCuThVWdh8L",
      "policy_version": "ai-photoreal-portrait-narrative-v2",
      "status": "confirmed",
      "subject": {
        "id": "sceneweaver:und:9HSCRlb2uQCuThVWdh8L",
        "platform": "sceneweaver",
        "work_id": "9HSCRlb2uQCuThVWdh8L",
        "language": "und",
        "original_title": "The Wolf Heir's Secret",
        "media_version": "sceneweaver-public-descriptor-v1:3e5e8dc7125e35c50379aca41f20668f5f762812c381465780c1da8b2de8919a",
        "entry_url": "https://www.sceneweaver.ai/watch/9HSCRlb2uQCuThVWdh8L",
        "edition": "public_release_unspecified"
      },
      "verified_at": "2026-10-15T11:55:07.810Z",
      "verified_by": "/root + /root/v13_media_review",
      "supersedes_ref": null,
      "decisions": {
        "production_method": {
          "value": "ai_generated_core_visuals",
          "status": "confirmed",
          "evidence_refs": [
            "scene-production-9HSCRlb2uQCuThVWdh8L"
          ]
        },
        "visual_medium": {
          "value": "photoreal_human_style",
          "status": "confirmed",
          "evidence_refs": [
            "scene-playback-9HSCRlb2uQCuThVWdh8L"
          ]
        },
        "orientation": {
          "value": "portrait",
          "status": "confirmed",
          "evidence_refs": [
            "scene-playback-9HSCRlb2uQCuThVWdh8L"
          ]
        },
        "narrative_kind": {
          "value": "narrative_drama",
          "status": "confirmed",
          "evidence_refs": [
            "scene-playback-9HSCRlb2uQCuThVWdh8L"
          ]
        }
      },
      "evidence": [
        {
          "schema_version": "classification-evidence-v1",
          "status": "confirmed",
          "subject": {
            "id": "sceneweaver:und:9HSCRlb2uQCuThVWdh8L",
            "platform": "sceneweaver",
            "work_id": "9HSCRlb2uQCuThVWdh8L",
            "language": "und",
            "original_title": "The Wolf Heir's Secret",
            "media_version": "sceneweaver-public-descriptor-v1:3e5e8dc7125e35c50379aca41f20668f5f762812c381465780c1da8b2de8919a",
            "entry_url": "https://www.sceneweaver.ai/watch/9HSCRlb2uQCuThVWdh8L",
            "edition": "public_release_unspecified"
          },
          "verified_at": "2026-10-15T11:55:07.810Z",
          "verified_by": "/root + /root/v13_media_review",
          "scope": "exact_work_version",
          "id": "scene-production-9HSCRlb2uQCuThVWdh8L",
          "kind": "production_statement",
          "source_kind": "official_work_publisher",
          "statement_subject": "core_visual_production",
          "production_method": "ai_generated_core_visuals",
          "source_url": "https://www.sceneweaver.ai/originals/the-wolf-heir-s-secret--ZFyq7AMcm8aIagkybgvf",
          "locator": "Flight main / specific show production section; declared EP.2 membership",
          "excerpt": "Script, cast, design, shots, render — produced end-to-end in the same studio you can use today.",
          "content_sha256": "f1c239c0cf6f4d0837b41637a48eed7b29a9a3303be77833f31c6dda65511799",
          "source_original_sha256": "f1c239c0cf6f4d0837b41637a48eed7b29a9a3303be77833f31c6dda65511799",
          "observed_at": "2026-10-15T11:28:49.460Z",
          "publisher_identity": {
            "publisher_id": "SceneWeaver official studio",
            "source_url": "https://www.sceneweaver.ai/originals/the-wolf-heir-s-secret--ZFyq7AMcm8aIagkybgvf",
            "locator": "Exact official work production declaration",
            "excerpt": "This show was made with SceneWeaver.",
            "content_sha256": "f1c239c0cf6f4d0837b41637a48eed7b29a9a3303be77833f31c6dda65511799",
            "observed_at": "2026-10-15T11:28:49.460Z"
          },
          "publication_membership": {
            "show_id": "ZFyq7AMcm8aIagkybgvf",
            "show_url": "https://www.sceneweaver.ai/originals/the-wolf-heir-s-secret--ZFyq7AMcm8aIagkybgvf",
            "publication_id": "9HSCRlb2uQCuThVWdh8L",
            "episode_number": 2,
            "membership_html_sha256": "f1c239c0cf6f4d0837b41637a48eed7b29a9a3303be77833f31c6dda65511799"
          }
        },
        {
          "schema_version": "classification-evidence-v2",
          "status": "confirmed",
          "subject": {
            "id": "sceneweaver:und:9HSCRlb2uQCuThVWdh8L",
            "platform": "sceneweaver",
            "work_id": "9HSCRlb2uQCuThVWdh8L",
            "language": "und",
            "original_title": "The Wolf Heir's Secret",
            "media_version": "sceneweaver-public-descriptor-v1:3e5e8dc7125e35c50379aca41f20668f5f762812c381465780c1da8b2de8919a",
            "entry_url": "https://www.sceneweaver.ai/watch/9HSCRlb2uQCuThVWdh8L",
            "edition": "public_release_unspecified"
          },
          "verified_at": "2026-10-15T11:55:07.810Z",
          "verified_by": "/root + /root/v13_media_review",
          "scope": "exact_work_version",
          "id": "scene-playback-9HSCRlb2uQCuThVWdh8L",
          "kind": "official_playback_review",
          "source_kind": "official_player",
          "review_scope": "actual_main_program",
          "review_method": "sampled_frames",
          "source_url": "https://www.sceneweaver.ai/watch/9HSCRlb2uQCuThVWdh8L",
          "locator": "Exact official player sample at 30.262677 seconds; video URI hash equals captured descriptor.video",
          "excerpt": "Sampled official player evidence only; no full episode viewing or audio-language assertion.",
          "content_sha256": "fbb690ca20d8bd94812a66a158494e3d095234ca4ae736589794201c208d18f8",
          "observed_at": "2026-10-15T11:33:32.588Z",
          "provenance": {
            "watch_html_sha256": "9288b3f187eea6947eb49adf68928b9f8443a4475872ed0554d0bac268b776ae",
            "frame_sha256": "cd04a4830839ad7604568ec7e5378eec6a232e765ee0b0fc296d368249237d44",
            "primary_review_sha256": "a7d9671d29aed1cdff95c7258ad390a762dfeb7bcf1a223c5f6c19a774cfad52",
            "partner_review_sha256": "9ed3a303389ddb2609ee9d08a98335645ae3514e28528b30ffec1731249a96e6",
            "combined_review_sha256": "22179404f7f332b26b5440dcb96e01016930f66452e82327b783e7f1f84299b1",
            "pre_post_consistency": "legacy_absent_not_claimed"
          },
          "playback": {
            "entry_url": "https://www.sceneweaver.ai/watch/9HSCRlb2uQCuThVWdh8L",
            "media_version": "sceneweaver-public-descriptor-v1:3e5e8dc7125e35c50379aca41f20668f5f762812c381465780c1da8b2de8919a",
            "edition": "public_release_unspecified",
            "media_reference": {
              "url": "https://storage.googleapis.com/sceneweaver-pro-assets/renders/9uuzwpnray.mp4",
              "sha256": "60abda00434e898bddcaeea49ef98acae15ab9237e41baf8f7e9ead6e01c1f24",
              "hash_kind": "url_string_sha256"
            },
            "duration_seconds": 64.042667,
            "catalogue_declared_duration_seconds": 303,
            "duration_mismatch_unresolved": true,
            "audio_language": "unknown",
            "continuous_playback_review": false,
            "samples": [
              {
                "at_seconds": 30.262677,
                "frame_sha256": "cd04a4830839ad7604568ec7e5378eec6a232e765ee0b0fc296d368249237d44",
                "review_sha256": "22179404f7f332b26b5440dcb96e01016930f66452e82327b783e7f1f84299b1",
                "visual_medium": "photoreal_human_style",
                "narrative_kind": "narrative_drama",
                "visual_basis": "Actual sample shows a photoreal woman in a dark cloak, with naturalistic face, skin and fabric. Independent review: Actual sample shows a realistic woman in a black hooded cloak, with photoreal face, lips, eyes, hair and fabric detail; no drawn-animation appearance observed.",
                "narrative_basis": "Official exact series synopsis and EP.2 membership plus an enacted character scene support sampled narrative classification. Independent review: Exact official EP.2 identity and supernatural nurse/werewolf-heir synopsis, together with the staged cloaked-character close-up, support narrative classification in sampled scope. A screenshot cannot independently establish spoken language or a continuous speaking action.",
                "geometry": {
                  "display": {
                    "width": 1080,
                    "height": 1920
                  },
                  "player": {
                    "height": 720,
                    "width": 405
                  },
                  "effective": {
                    "height": 720,
                    "width": 405
                  },
                  "css_crop": false,
                  "metadata_status": "not_normally_available",
                  "encoded": null,
                  "metadata": null,
                  "note": "videoWidth/videoHeight support natural displayed dimensions. Encoded width, rotation and SAR were not obtained and must not be invented.",
                  "composition": "native_frame"
                }
              }
            ]
          }
        }
      ]
    },
    {
      "schema_version": "classification-record-v1",
      "id": "scene-classification-ABFRfh6Bz4Ddxnn5iklv",
      "policy_version": "ai-photoreal-portrait-narrative-v2",
      "status": "confirmed",
      "subject": {
        "id": "sceneweaver:und:ABFRfh6Bz4Ddxnn5iklv",
        "platform": "sceneweaver",
        "work_id": "ABFRfh6Bz4Ddxnn5iklv",
        "language": "und",
        "original_title": "The Wolf Heir's Secret",
        "media_version": "sceneweaver-public-descriptor-v1:bb4c56fa51708996c82ac4b34f5f10e6d36259f79c167385e8eb56c3ae8a4902",
        "entry_url": "https://www.sceneweaver.ai/watch/ABFRfh6Bz4Ddxnn5iklv",
        "edition": "public_release_unspecified"
      },
      "verified_at": "2026-10-15T11:55:07.810Z",
      "verified_by": "/root + /root/v13_media_review",
      "supersedes_ref": null,
      "decisions": {
        "production_method": {
          "value": "ai_generated_core_visuals",
          "status": "confirmed",
          "evidence_refs": [
            "scene-production-ABFRfh6Bz4Ddxnn5iklv"
          ]
        },
        "visual_medium": {
          "value": "photoreal_human_style",
          "status": "confirmed",
          "evidence_refs": [
            "scene-playback-ABFRfh6Bz4Ddxnn5iklv"
          ]
        },
        "orientation": {
          "value": "portrait",
          "status": "confirmed",
          "evidence_refs": [
            "scene-playback-ABFRfh6Bz4Ddxnn5iklv"
          ]
        },
        "narrative_kind": {
          "value": "narrative_drama",
          "status": "confirmed",
          "evidence_refs": [
            "scene-playback-ABFRfh6Bz4Ddxnn5iklv"
          ]
        }
      },
      "evidence": [
        {
          "schema_version": "classification-evidence-v1",
          "status": "confirmed",
          "subject": {
            "id": "sceneweaver:und:ABFRfh6Bz4Ddxnn5iklv",
            "platform": "sceneweaver",
            "work_id": "ABFRfh6Bz4Ddxnn5iklv",
            "language": "und",
            "original_title": "The Wolf Heir's Secret",
            "media_version": "sceneweaver-public-descriptor-v1:bb4c56fa51708996c82ac4b34f5f10e6d36259f79c167385e8eb56c3ae8a4902",
            "entry_url": "https://www.sceneweaver.ai/watch/ABFRfh6Bz4Ddxnn5iklv",
            "edition": "public_release_unspecified"
          },
          "verified_at": "2026-10-15T11:55:07.810Z",
          "verified_by": "/root + /root/v13_media_review",
          "scope": "exact_work_version",
          "id": "scene-production-ABFRfh6Bz4Ddxnn5iklv",
          "kind": "production_statement",
          "source_kind": "official_work_publisher",
          "statement_subject": "core_visual_production",
          "production_method": "ai_generated_core_visuals",
          "source_url": "https://www.sceneweaver.ai/originals/the-wolf-heir-s-secret--ZFyq7AMcm8aIagkybgvf",
          "locator": "Flight main / specific show production section; declared EP.3 membership",
          "excerpt": "Script, cast, design, shots, render — produced end-to-end in the same studio you can use today.",
          "content_sha256": "f1c239c0cf6f4d0837b41637a48eed7b29a9a3303be77833f31c6dda65511799",
          "source_original_sha256": "f1c239c0cf6f4d0837b41637a48eed7b29a9a3303be77833f31c6dda65511799",
          "observed_at": "2026-10-15T11:28:49.460Z",
          "publisher_identity": {
            "publisher_id": "SceneWeaver official studio",
            "source_url": "https://www.sceneweaver.ai/originals/the-wolf-heir-s-secret--ZFyq7AMcm8aIagkybgvf",
            "locator": "Exact official work production declaration",
            "excerpt": "This show was made with SceneWeaver.",
            "content_sha256": "f1c239c0cf6f4d0837b41637a48eed7b29a9a3303be77833f31c6dda65511799",
            "observed_at": "2026-10-15T11:28:49.460Z"
          },
          "publication_membership": {
            "show_id": "ZFyq7AMcm8aIagkybgvf",
            "show_url": "https://www.sceneweaver.ai/originals/the-wolf-heir-s-secret--ZFyq7AMcm8aIagkybgvf",
            "publication_id": "ABFRfh6Bz4Ddxnn5iklv",
            "episode_number": 3,
            "membership_html_sha256": "f1c239c0cf6f4d0837b41637a48eed7b29a9a3303be77833f31c6dda65511799"
          }
        },
        {
          "schema_version": "classification-evidence-v2",
          "status": "confirmed",
          "subject": {
            "id": "sceneweaver:und:ABFRfh6Bz4Ddxnn5iklv",
            "platform": "sceneweaver",
            "work_id": "ABFRfh6Bz4Ddxnn5iklv",
            "language": "und",
            "original_title": "The Wolf Heir's Secret",
            "media_version": "sceneweaver-public-descriptor-v1:bb4c56fa51708996c82ac4b34f5f10e6d36259f79c167385e8eb56c3ae8a4902",
            "entry_url": "https://www.sceneweaver.ai/watch/ABFRfh6Bz4Ddxnn5iklv",
            "edition": "public_release_unspecified"
          },
          "verified_at": "2026-10-15T11:55:07.810Z",
          "verified_by": "/root + /root/v13_media_review",
          "scope": "exact_work_version",
          "id": "scene-playback-ABFRfh6Bz4Ddxnn5iklv",
          "kind": "official_playback_review",
          "source_kind": "official_player",
          "review_scope": "actual_main_program",
          "review_method": "sampled_frames",
          "source_url": "https://www.sceneweaver.ai/watch/ABFRfh6Bz4Ddxnn5iklv",
          "locator": "Exact official player sample at 10.432739 seconds; video URI hash equals captured descriptor.video",
          "excerpt": "Sampled official player evidence only; no full episode viewing or audio-language assertion.",
          "content_sha256": "90dffa0e107614cad294ed29516fc0db5a2d72160a02eb19b7924213eea6dc32",
          "observed_at": "2026-10-15T11:35:34.810Z",
          "provenance": {
            "watch_html_sha256": "63e1836d88f6844e272cb69c1ba8c65b2ac8680d46792c5862d4b8e5ae34428d",
            "frame_sha256": "a3adf8d160a70963061067a77c412a57e8a464bc6536d9a2aa1fcb3a9c1775ea",
            "primary_review_sha256": "a7d9671d29aed1cdff95c7258ad390a762dfeb7bcf1a223c5f6c19a774cfad52",
            "partner_review_sha256": "9ed3a303389ddb2609ee9d08a98335645ae3514e28528b30ffec1731249a96e6",
            "combined_review_sha256": "78d3d546be133faf2cbb15349bcaebde43787d06d85784ce38523f75d46562c5",
            "pre_post_consistency": "legacy_absent_not_claimed"
          },
          "playback": {
            "entry_url": "https://www.sceneweaver.ai/watch/ABFRfh6Bz4Ddxnn5iklv",
            "media_version": "sceneweaver-public-descriptor-v1:bb4c56fa51708996c82ac4b34f5f10e6d36259f79c167385e8eb56c3ae8a4902",
            "edition": "public_release_unspecified",
            "media_reference": {
              "url": "https://storage.googleapis.com/sceneweaver-pro-assets/renders/tex2uk6ro1.mp4",
              "sha256": "43b869ff622535eb0237c4a808f8c6afe34480e50a5ba8efda089c01474f8678",
              "hash_kind": "url_string_sha256"
            },
            "duration_seconds": 24.042667,
            "catalogue_declared_duration_seconds": 125,
            "duration_mismatch_unresolved": true,
            "audio_language": "unknown",
            "continuous_playback_review": false,
            "samples": [
              {
                "at_seconds": 10.432739,
                "frame_sha256": "a3adf8d160a70963061067a77c412a57e8a464bc6536d9a2aa1fcb3a9c1775ea",
                "review_sha256": "78d3d546be133faf2cbb15349bcaebde43787d06d85784ce38523f75d46562c5",
                "visual_medium": "photoreal_human_style",
                "narrative_kind": "narrative_drama",
                "visual_basis": "Actual replay sample shows realistic human hands, wrist, boots, clothing and back of a head interacting with a glowing prop in snow; no face inspection is claimed. Independent review: Actual sample shows realistic human wrists/hands, clothed body, boot and the back of a long-haired head in a snow-covered setting, interacting with a glowing prop. The image supports photoreal human-body style; it does not contain or establish a facial close-up.",
                "narrative_basis": "Exact EP.3 membership and official series synopsis plus staged character/prop interaction support sampled narrative classification. Independent review: Exact official EP.3 identity and supernatural story synopsis, with enacted human interaction around a glowing prop, support sampled narrative classification. Not a complete plot or episode review.",
                "geometry": {
                  "display": {
                    "width": 1080,
                    "height": 1920
                  },
                  "player": {
                    "height": 720,
                    "width": 405
                  },
                  "effective": {
                    "height": 720,
                    "width": 405
                  },
                  "css_crop": false,
                  "metadata_status": "not_normally_available",
                  "encoded": null,
                  "metadata": null,
                  "note": "videoWidth/videoHeight support natural displayed dimensions. Encoded width, rotation and SAR were not obtained and must not be invented.",
                  "composition": "native_frame"
                }
              }
            ]
          }
        }
      ]
    },
    {
      "schema_version": "classification-record-v1",
      "id": "scene-classification-1uCpNLSCJ1mWtSrfmrUj",
      "policy_version": "ai-photoreal-portrait-narrative-v2",
      "status": "confirmed",
      "subject": {
        "id": "sceneweaver:und:1uCpNLSCJ1mWtSrfmrUj",
        "platform": "sceneweaver",
        "work_id": "1uCpNLSCJ1mWtSrfmrUj",
        "language": "und",
        "original_title": "Hunt of Vine and Scale",
        "media_version": "sceneweaver-public-descriptor-v1:6cf36d2998be6dbd38fdf025aa8d3efbd80090aafafac87f9c9988bccc4843e7",
        "entry_url": "https://www.sceneweaver.ai/watch/1uCpNLSCJ1mWtSrfmrUj",
        "edition": "public_release_unspecified"
      },
      "verified_at": "2026-10-15T11:55:07.810Z",
      "verified_by": "/root + /root/v13_media_review",
      "supersedes_ref": null,
      "decisions": {
        "production_method": {
          "value": "ai_generated_core_visuals",
          "status": "confirmed",
          "evidence_refs": [
            "scene-production-1uCpNLSCJ1mWtSrfmrUj"
          ]
        },
        "visual_medium": {
          "value": "photoreal_human_style",
          "status": "confirmed",
          "evidence_refs": [
            "scene-playback-1uCpNLSCJ1mWtSrfmrUj"
          ]
        },
        "orientation": {
          "value": "portrait",
          "status": "confirmed",
          "evidence_refs": [
            "scene-playback-1uCpNLSCJ1mWtSrfmrUj"
          ]
        },
        "narrative_kind": {
          "value": "narrative_drama",
          "status": "confirmed",
          "evidence_refs": [
            "scene-playback-1uCpNLSCJ1mWtSrfmrUj"
          ]
        }
      },
      "evidence": [
        {
          "schema_version": "classification-evidence-v1",
          "status": "confirmed",
          "subject": {
            "id": "sceneweaver:und:1uCpNLSCJ1mWtSrfmrUj",
            "platform": "sceneweaver",
            "work_id": "1uCpNLSCJ1mWtSrfmrUj",
            "language": "und",
            "original_title": "Hunt of Vine and Scale",
            "media_version": "sceneweaver-public-descriptor-v1:6cf36d2998be6dbd38fdf025aa8d3efbd80090aafafac87f9c9988bccc4843e7",
            "entry_url": "https://www.sceneweaver.ai/watch/1uCpNLSCJ1mWtSrfmrUj",
            "edition": "public_release_unspecified"
          },
          "verified_at": "2026-10-15T11:55:07.810Z",
          "verified_by": "/root + /root/v13_media_review",
          "scope": "exact_work_version",
          "id": "scene-production-1uCpNLSCJ1mWtSrfmrUj",
          "kind": "production_statement",
          "source_kind": "official_work_publisher",
          "statement_subject": "core_visual_production",
          "production_method": "ai_generated_core_visuals",
          "source_url": "https://www.sceneweaver.ai/originals/hunt-of-vine-and-scale--UdqHXWsRkG65mg8ifz0V",
          "locator": "Flight main / specific show production section; declared EP.1 membership",
          "excerpt": "Script, cast, design, shots, render — produced end-to-end in the same studio you can use today.",
          "content_sha256": "766ed4f463ab98afba417eee5affbad46cd36b4a5cb36ca2944eeb598a9e9aed",
          "source_original_sha256": "766ed4f463ab98afba417eee5affbad46cd36b4a5cb36ca2944eeb598a9e9aed",
          "observed_at": "2026-10-15T11:28:51.547Z",
          "publisher_identity": {
            "publisher_id": "SceneWeaver official studio",
            "source_url": "https://www.sceneweaver.ai/originals/hunt-of-vine-and-scale--UdqHXWsRkG65mg8ifz0V",
            "locator": "Exact official work production declaration",
            "excerpt": "This show was made with SceneWeaver.",
            "content_sha256": "766ed4f463ab98afba417eee5affbad46cd36b4a5cb36ca2944eeb598a9e9aed",
            "observed_at": "2026-10-15T11:28:51.547Z"
          },
          "publication_membership": {
            "show_id": "UdqHXWsRkG65mg8ifz0V",
            "show_url": "https://www.sceneweaver.ai/originals/hunt-of-vine-and-scale--UdqHXWsRkG65mg8ifz0V",
            "publication_id": "1uCpNLSCJ1mWtSrfmrUj",
            "episode_number": 1,
            "membership_html_sha256": "766ed4f463ab98afba417eee5affbad46cd36b4a5cb36ca2944eeb598a9e9aed"
          }
        },
        {
          "schema_version": "classification-evidence-v2",
          "status": "confirmed",
          "subject": {
            "id": "sceneweaver:und:1uCpNLSCJ1mWtSrfmrUj",
            "platform": "sceneweaver",
            "work_id": "1uCpNLSCJ1mWtSrfmrUj",
            "language": "und",
            "original_title": "Hunt of Vine and Scale",
            "media_version": "sceneweaver-public-descriptor-v1:6cf36d2998be6dbd38fdf025aa8d3efbd80090aafafac87f9c9988bccc4843e7",
            "entry_url": "https://www.sceneweaver.ai/watch/1uCpNLSCJ1mWtSrfmrUj",
            "edition": "public_release_unspecified"
          },
          "verified_at": "2026-10-15T11:55:07.810Z",
          "verified_by": "/root + /root/v13_media_review",
          "scope": "exact_work_version",
          "id": "scene-playback-1uCpNLSCJ1mWtSrfmrUj",
          "kind": "official_playback_review",
          "source_kind": "official_player",
          "review_scope": "actual_main_program",
          "review_method": "sampled_frames",
          "source_url": "https://www.sceneweaver.ai/watch/1uCpNLSCJ1mWtSrfmrUj",
          "locator": "Exact official player sample at 26.919774 seconds; video URI hash equals captured descriptor.video",
          "excerpt": "Sampled official player evidence only; no full episode viewing or audio-language assertion.",
          "content_sha256": "ac8c36e6a0041f847af86f393824358fbe8455b0b4b1a8f335222bf5c1a4ee27",
          "observed_at": "2026-10-15T11:36:07.491Z",
          "provenance": {
            "watch_html_sha256": "69e0b47da210092a2b3d504ef680dd380fbc35c4f8c5234e4ada14f15572ab35",
            "frame_sha256": "8fb38c2f79092939cbd29d73b73547702f23fe5067c43a792f24ce6a1a3c86d8",
            "primary_review_sha256": "a7d9671d29aed1cdff95c7258ad390a762dfeb7bcf1a223c5f6c19a774cfad52",
            "partner_review_sha256": "9ed3a303389ddb2609ee9d08a98335645ae3514e28528b30ffec1731249a96e6",
            "combined_review_sha256": "63aa140c728dfbaf06afa75470f082834cf007b59ab29b6742a5ea707316a68a",
            "pre_post_consistency": "legacy_absent_not_claimed"
          },
          "playback": {
            "entry_url": "https://www.sceneweaver.ai/watch/1uCpNLSCJ1mWtSrfmrUj",
            "media_version": "sceneweaver-public-descriptor-v1:6cf36d2998be6dbd38fdf025aa8d3efbd80090aafafac87f9c9988bccc4843e7",
            "edition": "public_release_unspecified",
            "media_reference": {
              "url": "https://storage.googleapis.com/sceneweaver-pro-assets/renders/zuii8lwgpk.mp4",
              "sha256": "97e1ebe9693a949a11eaea944df5e4a1bcec3d2d3f72c6526109fcc2ff74b8f0",
              "hash_kind": "url_string_sha256"
            },
            "duration_seconds": 56.042667,
            "catalogue_declared_duration_seconds": 368,
            "duration_mismatch_unresolved": true,
            "audio_language": "unknown",
            "continuous_playback_review": false,
            "samples": [
              {
                "at_seconds": 26.919774,
                "frame_sha256": "8fb38c2f79092939cbd29d73b73547702f23fe5067c43a792f24ce6a1a3c86d8",
                "review_sha256": "63aa140c728dfbaf06afa75470f082834cf007b59ab29b6742a5ea707316a68a",
                "visual_medium": "photoreal_human_style",
                "narrative_kind": "narrative_drama",
                "visual_basis": "Actual sample shows a photoreal human face, hands and clothing amid jungle vines and firelight. Independent review: Actual sample shows a photoreal human figure with face, raised hands and clothes amid vines and firelight; naturalistic body/material appearance rather than drawn animation.",
                "narrative_basis": "Exact episode and official warrior-clan/huntress/poacher conflict synopsis plus enacted jungle scene support sampled narrative classification. Independent review: Exact official EP.1 identity and jungle-fantasy story synopsis, together with the staged human action amid vines and flame, support sampled narrative classification only.",
                "geometry": {
                  "display": {
                    "width": 1080,
                    "height": 1920
                  },
                  "player": {
                    "height": 720,
                    "width": 405
                  },
                  "effective": {
                    "height": 720,
                    "width": 405
                  },
                  "css_crop": false,
                  "metadata_status": "not_normally_available",
                  "encoded": null,
                  "metadata": null,
                  "note": "videoWidth/videoHeight support natural displayed dimensions. Encoded width, rotation and SAR were not obtained and must not be invented.",
                  "composition": "native_frame"
                }
              }
            ]
          }
        }
      ]
    },
    {
      "schema_version": "classification-record-v1",
      "id": "scene-classification-SdyAnI224FxEgWPrnnvJ",
      "policy_version": "ai-photoreal-portrait-narrative-v2",
      "status": "confirmed",
      "subject": {
        "id": "sceneweaver:und:SdyAnI224FxEgWPrnnvJ",
        "platform": "sceneweaver",
        "work_id": "SdyAnI224FxEgWPrnnvJ",
        "language": "und",
        "original_title": "Hunt of Vine and Scale",
        "media_version": "sceneweaver-public-descriptor-v1:b535aaa972a098989c9bf2def127c71b16f70fa676be1e90d1e763cf49803e03",
        "entry_url": "https://www.sceneweaver.ai/watch/SdyAnI224FxEgWPrnnvJ",
        "edition": "public_release_unspecified"
      },
      "verified_at": "2026-10-15T11:55:07.810Z",
      "verified_by": "/root + /root/v13_media_review",
      "supersedes_ref": null,
      "decisions": {
        "production_method": {
          "value": "ai_generated_core_visuals",
          "status": "confirmed",
          "evidence_refs": [
            "scene-production-SdyAnI224FxEgWPrnnvJ"
          ]
        },
        "visual_medium": {
          "value": "photoreal_human_style",
          "status": "confirmed",
          "evidence_refs": [
            "scene-playback-SdyAnI224FxEgWPrnnvJ"
          ]
        },
        "orientation": {
          "value": "portrait",
          "status": "confirmed",
          "evidence_refs": [
            "scene-playback-SdyAnI224FxEgWPrnnvJ"
          ]
        },
        "narrative_kind": {
          "value": "narrative_drama",
          "status": "confirmed",
          "evidence_refs": [
            "scene-playback-SdyAnI224FxEgWPrnnvJ"
          ]
        }
      },
      "evidence": [
        {
          "schema_version": "classification-evidence-v1",
          "status": "confirmed",
          "subject": {
            "id": "sceneweaver:und:SdyAnI224FxEgWPrnnvJ",
            "platform": "sceneweaver",
            "work_id": "SdyAnI224FxEgWPrnnvJ",
            "language": "und",
            "original_title": "Hunt of Vine and Scale",
            "media_version": "sceneweaver-public-descriptor-v1:b535aaa972a098989c9bf2def127c71b16f70fa676be1e90d1e763cf49803e03",
            "entry_url": "https://www.sceneweaver.ai/watch/SdyAnI224FxEgWPrnnvJ",
            "edition": "public_release_unspecified"
          },
          "verified_at": "2026-10-15T11:55:07.810Z",
          "verified_by": "/root + /root/v13_media_review",
          "scope": "exact_work_version",
          "id": "scene-production-SdyAnI224FxEgWPrnnvJ",
          "kind": "production_statement",
          "source_kind": "official_work_publisher",
          "statement_subject": "core_visual_production",
          "production_method": "ai_generated_core_visuals",
          "source_url": "https://www.sceneweaver.ai/originals/hunt-of-vine-and-scale--UdqHXWsRkG65mg8ifz0V",
          "locator": "Flight main / specific show production section; declared EP.2 membership",
          "excerpt": "Script, cast, design, shots, render — produced end-to-end in the same studio you can use today.",
          "content_sha256": "766ed4f463ab98afba417eee5affbad46cd36b4a5cb36ca2944eeb598a9e9aed",
          "source_original_sha256": "766ed4f463ab98afba417eee5affbad46cd36b4a5cb36ca2944eeb598a9e9aed",
          "observed_at": "2026-10-15T11:28:51.547Z",
          "publisher_identity": {
            "publisher_id": "SceneWeaver official studio",
            "source_url": "https://www.sceneweaver.ai/originals/hunt-of-vine-and-scale--UdqHXWsRkG65mg8ifz0V",
            "locator": "Exact official work production declaration",
            "excerpt": "This show was made with SceneWeaver.",
            "content_sha256": "766ed4f463ab98afba417eee5affbad46cd36b4a5cb36ca2944eeb598a9e9aed",
            "observed_at": "2026-10-15T11:28:51.547Z"
          },
          "publication_membership": {
            "show_id": "UdqHXWsRkG65mg8ifz0V",
            "show_url": "https://www.sceneweaver.ai/originals/hunt-of-vine-and-scale--UdqHXWsRkG65mg8ifz0V",
            "publication_id": "SdyAnI224FxEgWPrnnvJ",
            "episode_number": 2,
            "membership_html_sha256": "766ed4f463ab98afba417eee5affbad46cd36b4a5cb36ca2944eeb598a9e9aed"
          }
        },
        {
          "schema_version": "classification-evidence-v2",
          "status": "confirmed",
          "subject": {
            "id": "sceneweaver:und:SdyAnI224FxEgWPrnnvJ",
            "platform": "sceneweaver",
            "work_id": "SdyAnI224FxEgWPrnnvJ",
            "language": "und",
            "original_title": "Hunt of Vine and Scale",
            "media_version": "sceneweaver-public-descriptor-v1:b535aaa972a098989c9bf2def127c71b16f70fa676be1e90d1e763cf49803e03",
            "entry_url": "https://www.sceneweaver.ai/watch/SdyAnI224FxEgWPrnnvJ",
            "edition": "public_release_unspecified"
          },
          "verified_at": "2026-10-15T11:55:07.810Z",
          "verified_by": "/root + /root/v13_media_review",
          "scope": "exact_work_version",
          "id": "scene-playback-SdyAnI224FxEgWPrnnvJ",
          "kind": "official_playback_review",
          "source_kind": "official_player",
          "review_scope": "actual_main_program",
          "review_method": "sampled_frames",
          "source_url": "https://www.sceneweaver.ai/watch/SdyAnI224FxEgWPrnnvJ",
          "locator": "Exact official player sample at 5.999703 seconds; video URI hash equals captured descriptor.video",
          "excerpt": "Sampled official player evidence only; no full episode viewing or audio-language assertion.",
          "content_sha256": "dfeeb1bc0b7d96df6e8fbee800d052410be5d01e080f837f2e02973cfc31ba0d",
          "observed_at": "2026-10-15T11:44:09.809Z",
          "provenance": {
            "watch_html_sha256": "fe40cf3aec51933949225ede90d4ec264831c6c2109f091e79e52e019bc2189b",
            "frame_sha256": "8849cce23897a30e5c9dac38249fe3a30bc381c7a5e1dd1c2c0a88c06526a5d1",
            "primary_review_sha256": "a7d9671d29aed1cdff95c7258ad390a762dfeb7bcf1a223c5f6c19a774cfad52",
            "partner_review_sha256": "9ed3a303389ddb2609ee9d08a98335645ae3514e28528b30ffec1731249a96e6",
            "combined_review_sha256": "c62cea61c41263cdd813a87b7ced8812bded95960f5e18ee5d61e2ee25701cc7",
            "pre_post_consistency": "verified"
          },
          "playback": {
            "entry_url": "https://www.sceneweaver.ai/watch/SdyAnI224FxEgWPrnnvJ",
            "media_version": "sceneweaver-public-descriptor-v1:b535aaa972a098989c9bf2def127c71b16f70fa676be1e90d1e763cf49803e03",
            "edition": "public_release_unspecified",
            "media_reference": {
              "url": "https://storage.googleapis.com/sceneweaver-pro-assets/renders/hnaatgeq6v.mp4",
              "sha256": "35f9a3b09e270f92016744b4febfef4e718c6327b28bad21b895208d97b45dde",
              "hash_kind": "url_string_sha256"
            },
            "duration_seconds": 32.042667,
            "catalogue_declared_duration_seconds": 212,
            "duration_mismatch_unresolved": true,
            "audio_language": "unknown",
            "continuous_playback_review": false,
            "samples": [
              {
                "at_seconds": 5.999703,
                "frame_sha256": "8849cce23897a30e5c9dac38249fe3a30bc381c7a5e1dd1c2c0a88c06526a5d1",
                "review_sha256": "c62cea61c41263cdd813a87b7ced8812bded95960f5e18ee5d61e2ee25701cc7",
                "visual_medium": "photoreal_human_style",
                "narrative_kind": "narrative_drama",
                "visual_basis": "Correct EP.2 early sample shows a photoreal woman with feather headwear interacting face to face with a large bird; bird-only earlier samples did not establish human style. Independent review: Actual sample shows a realistic woman in profile wearing a forehead band and feathers, looking toward a large bird-of-prey head. Human skin, facial structure, hair and clothing are photoreal rather than drawn animation. The nonhuman fantasy creature does not remove the observed human style.",
                "narrative_basis": "Exact EP.2 membership, official bonded-creature/huntress synopsis and visible character/creature interaction support the sampled narrative. Independent review: Exact official EP.2 identity and jungle-fantasy narrative synopsis, with a staged character and creature interaction, support sampled narrative classification only.",
                "geometry": {
                  "display": {
                    "width": 1080,
                    "height": 1920
                  },
                  "player": {
                    "height": 720,
                    "width": 405
                  },
                  "effective": {
                    "height": 720,
                    "width": 405
                  },
                  "css_crop": false,
                  "metadata_status": "not_normally_available",
                  "encoded": null,
                  "metadata": null,
                  "note": "videoWidth/videoHeight support natural displayed dimensions. Encoded width, rotation and SAR were not obtained and must not be invented.",
                  "composition": "native_frame"
                }
              }
            ]
          }
        }
      ]
    },
    {
      "schema_version": "classification-record-v1",
      "id": "scene-classification-feay8lijuJF7889lPiSk",
      "policy_version": "ai-photoreal-portrait-narrative-v2",
      "status": "confirmed",
      "subject": {
        "id": "sceneweaver:und:feay8lijuJF7889lPiSk",
        "platform": "sceneweaver",
        "work_id": "feay8lijuJF7889lPiSk",
        "language": "und",
        "original_title": "Hunt of Vine and Scale",
        "media_version": "sceneweaver-public-descriptor-v1:8877734747e8c042509ee929b8ed38b309109cbf9455222c3bdb3550777f97ef",
        "entry_url": "https://www.sceneweaver.ai/watch/feay8lijuJF7889lPiSk",
        "edition": "public_release_unspecified"
      },
      "verified_at": "2026-10-15T11:55:07.810Z",
      "verified_by": "/root + /root/v13_media_review",
      "supersedes_ref": null,
      "decisions": {
        "production_method": {
          "value": "ai_generated_core_visuals",
          "status": "confirmed",
          "evidence_refs": [
            "scene-production-feay8lijuJF7889lPiSk"
          ]
        },
        "visual_medium": {
          "value": "photoreal_human_style",
          "status": "confirmed",
          "evidence_refs": [
            "scene-playback-feay8lijuJF7889lPiSk"
          ]
        },
        "orientation": {
          "value": "portrait",
          "status": "confirmed",
          "evidence_refs": [
            "scene-playback-feay8lijuJF7889lPiSk"
          ]
        },
        "narrative_kind": {
          "value": "narrative_drama",
          "status": "confirmed",
          "evidence_refs": [
            "scene-playback-feay8lijuJF7889lPiSk"
          ]
        }
      },
      "evidence": [
        {
          "schema_version": "classification-evidence-v1",
          "status": "confirmed",
          "subject": {
            "id": "sceneweaver:und:feay8lijuJF7889lPiSk",
            "platform": "sceneweaver",
            "work_id": "feay8lijuJF7889lPiSk",
            "language": "und",
            "original_title": "Hunt of Vine and Scale",
            "media_version": "sceneweaver-public-descriptor-v1:8877734747e8c042509ee929b8ed38b309109cbf9455222c3bdb3550777f97ef",
            "entry_url": "https://www.sceneweaver.ai/watch/feay8lijuJF7889lPiSk",
            "edition": "public_release_unspecified"
          },
          "verified_at": "2026-10-15T11:55:07.810Z",
          "verified_by": "/root + /root/v13_media_review",
          "scope": "exact_work_version",
          "id": "scene-production-feay8lijuJF7889lPiSk",
          "kind": "production_statement",
          "source_kind": "official_work_publisher",
          "statement_subject": "core_visual_production",
          "production_method": "ai_generated_core_visuals",
          "source_url": "https://www.sceneweaver.ai/originals/hunt-of-vine-and-scale--UdqHXWsRkG65mg8ifz0V",
          "locator": "Flight main / specific show production section; declared EP.3 membership",
          "excerpt": "Script, cast, design, shots, render — produced end-to-end in the same studio you can use today.",
          "content_sha256": "766ed4f463ab98afba417eee5affbad46cd36b4a5cb36ca2944eeb598a9e9aed",
          "source_original_sha256": "766ed4f463ab98afba417eee5affbad46cd36b4a5cb36ca2944eeb598a9e9aed",
          "observed_at": "2026-10-15T11:28:51.547Z",
          "publisher_identity": {
            "publisher_id": "SceneWeaver official studio",
            "source_url": "https://www.sceneweaver.ai/originals/hunt-of-vine-and-scale--UdqHXWsRkG65mg8ifz0V",
            "locator": "Exact official work production declaration",
            "excerpt": "This show was made with SceneWeaver.",
            "content_sha256": "766ed4f463ab98afba417eee5affbad46cd36b4a5cb36ca2944eeb598a9e9aed",
            "observed_at": "2026-10-15T11:28:51.547Z"
          },
          "publication_membership": {
            "show_id": "UdqHXWsRkG65mg8ifz0V",
            "show_url": "https://www.sceneweaver.ai/originals/hunt-of-vine-and-scale--UdqHXWsRkG65mg8ifz0V",
            "publication_id": "feay8lijuJF7889lPiSk",
            "episode_number": 3,
            "membership_html_sha256": "766ed4f463ab98afba417eee5affbad46cd36b4a5cb36ca2944eeb598a9e9aed"
          }
        },
        {
          "schema_version": "classification-evidence-v2",
          "status": "confirmed",
          "subject": {
            "id": "sceneweaver:und:feay8lijuJF7889lPiSk",
            "platform": "sceneweaver",
            "work_id": "feay8lijuJF7889lPiSk",
            "language": "und",
            "original_title": "Hunt of Vine and Scale",
            "media_version": "sceneweaver-public-descriptor-v1:8877734747e8c042509ee929b8ed38b309109cbf9455222c3bdb3550777f97ef",
            "entry_url": "https://www.sceneweaver.ai/watch/feay8lijuJF7889lPiSk",
            "edition": "public_release_unspecified"
          },
          "verified_at": "2026-10-15T11:55:07.810Z",
          "verified_by": "/root + /root/v13_media_review",
          "scope": "exact_work_version",
          "id": "scene-playback-feay8lijuJF7889lPiSk",
          "kind": "official_playback_review",
          "source_kind": "official_player",
          "review_scope": "actual_main_program",
          "review_method": "sampled_frames",
          "source_url": "https://www.sceneweaver.ai/watch/feay8lijuJF7889lPiSk",
          "locator": "Exact official player sample at 34.679851 seconds; video URI hash equals captured descriptor.video",
          "excerpt": "Sampled official player evidence only; no full episode viewing or audio-language assertion.",
          "content_sha256": "31d695f5a14f1aef517d2bf4bdd362d5a0a56b6bc47468858a6c7d6a51ab9e75",
          "observed_at": "2026-10-15T11:37:21.383Z",
          "provenance": {
            "watch_html_sha256": "9359ba3922888726e47a9b8bdf7af37c287c5eaabdaa1b25e9a37a70125fb6b9",
            "frame_sha256": "88c3ac4c79e81ecb2b0d44b2ea4dbf118dbf5d96cfef3925d10c0222c346a2e3",
            "primary_review_sha256": "a7d9671d29aed1cdff95c7258ad390a762dfeb7bcf1a223c5f6c19a774cfad52",
            "partner_review_sha256": "9ed3a303389ddb2609ee9d08a98335645ae3514e28528b30ffec1731249a96e6",
            "combined_review_sha256": "34e3cb8b4f1586add7680da74d66d239a1e02f812ee3759ae271cf1cec5e263d",
            "pre_post_consistency": "legacy_absent_not_claimed"
          },
          "playback": {
            "entry_url": "https://www.sceneweaver.ai/watch/feay8lijuJF7889lPiSk",
            "media_version": "sceneweaver-public-descriptor-v1:8877734747e8c042509ee929b8ed38b309109cbf9455222c3bdb3550777f97ef",
            "edition": "public_release_unspecified",
            "media_reference": {
              "url": "https://storage.googleapis.com/sceneweaver-pro-assets/renders/spf7mjga42.mp4",
              "sha256": "1510ba9dc6c30b28687a284a8bfa5896f99403758858f75b6099d0838c50e647",
              "hash_kind": "url_string_sha256"
            },
            "duration_seconds": 56.042667,
            "catalogue_declared_duration_seconds": 353,
            "duration_mismatch_unresolved": true,
            "audio_language": "unknown",
            "continuous_playback_review": false,
            "samples": [
              {
                "at_seconds": 34.679851,
                "frame_sha256": "88c3ac4c79e81ecb2b0d44b2ea4dbf118dbf5d96cfef3925d10c0222c346a2e3",
                "review_sha256": "34e3cb8b4f1586add7680da74d66d239a1e02f812ee3759ae271cf1cec5e263d",
                "visual_medium": "photoreal_human_style",
                "narrative_kind": "narrative_drama",
                "visual_basis": "Actual URL, media and EP.3 label identify the file misnamed hunt-e2 as EP.3: a photoreal woman with headwear carrying a torch. Independent review: Actual sample shows a realistic woman with a forehead band and braid near a torch, with visible skin, facial features and hand; photoreal style rather than drawn animation.",
                "narrative_basis": "Exact EP.3 identity and official series conflict synopsis plus the staged character/torch scene support sampled narrative classification. Independent review: Exact actual official EP.3 identity and jungle-fantasy synopsis, together with a staged costumed character and torch, support sampled narrative classification only.",
                "geometry": {
                  "display": {
                    "width": 1080,
                    "height": 1920
                  },
                  "player": {
                    "height": 720,
                    "width": 405
                  },
                  "effective": {
                    "height": 720,
                    "width": 405
                  },
                  "css_crop": false,
                  "metadata_status": "not_normally_available",
                  "encoded": null,
                  "metadata": null,
                  "note": "videoWidth/videoHeight support natural displayed dimensions. Encoded width, rotation and SAR were not obtained and must not be invented.",
                  "composition": "native_frame"
                }
              }
            ]
          }
        }
      ]
    },
    {
      "schema_version": "classification-record-v1",
      "id": "scene-classification-esif24KKCd7p4Quqqbt8",
      "policy_version": "ai-photoreal-portrait-narrative-v2",
      "status": "confirmed",
      "subject": {
        "id": "sceneweaver:und:esif24KKCd7p4Quqqbt8",
        "platform": "sceneweaver",
        "work_id": "esif24KKCd7p4Quqqbt8",
        "language": "und",
        "original_title": "A Bride Finds A Hidden Message In",
        "media_version": "sceneweaver-public-descriptor-v1:b4978e57694b2bc013e68c48fdf519461faad84dad00b2b81126a8db7825b4ae",
        "entry_url": "https://www.sceneweaver.ai/watch/esif24KKCd7p4Quqqbt8",
        "edition": "public_release_unspecified"
      },
      "verified_at": "2026-10-15T11:55:07.810Z",
      "verified_by": "/root + /root/v13_media_review",
      "supersedes_ref": null,
      "decisions": {
        "production_method": {
          "value": "ai_generated_core_visuals",
          "status": "confirmed",
          "evidence_refs": [
            "scene-production-esif24KKCd7p4Quqqbt8"
          ]
        },
        "visual_medium": {
          "value": "photoreal_human_style",
          "status": "confirmed",
          "evidence_refs": [
            "scene-playback-esif24KKCd7p4Quqqbt8"
          ]
        },
        "orientation": {
          "value": "portrait",
          "status": "confirmed",
          "evidence_refs": [
            "scene-playback-esif24KKCd7p4Quqqbt8"
          ]
        },
        "narrative_kind": {
          "value": "narrative_drama",
          "status": "confirmed",
          "evidence_refs": [
            "scene-playback-esif24KKCd7p4Quqqbt8"
          ]
        }
      },
      "evidence": [
        {
          "schema_version": "classification-evidence-v1",
          "status": "confirmed",
          "subject": {
            "id": "sceneweaver:und:esif24KKCd7p4Quqqbt8",
            "platform": "sceneweaver",
            "work_id": "esif24KKCd7p4Quqqbt8",
            "language": "und",
            "original_title": "A Bride Finds A Hidden Message In",
            "media_version": "sceneweaver-public-descriptor-v1:b4978e57694b2bc013e68c48fdf519461faad84dad00b2b81126a8db7825b4ae",
            "entry_url": "https://www.sceneweaver.ai/watch/esif24KKCd7p4Quqqbt8",
            "edition": "public_release_unspecified"
          },
          "verified_at": "2026-10-15T11:55:07.810Z",
          "verified_by": "/root + /root/v13_media_review",
          "scope": "exact_work_version",
          "id": "scene-production-esif24KKCd7p4Quqqbt8",
          "kind": "production_statement",
          "source_kind": "official_work_publisher",
          "statement_subject": "core_visual_production",
          "production_method": "ai_generated_core_visuals",
          "source_url": "https://www.sceneweaver.ai/originals/vows-in-the-margins--a256TBY0z5KIOtyFpivW",
          "locator": "Flight main / specific show production section; declared EP.1 membership",
          "excerpt": "Script, cast, design, shots, render — produced end-to-end in the same studio you can use today.",
          "content_sha256": "b1ec136af03cd71bee788ca490097ae6ed85cc0bfa811954c9dc9c0828d6f441",
          "source_original_sha256": "b1ec136af03cd71bee788ca490097ae6ed85cc0bfa811954c9dc9c0828d6f441",
          "observed_at": "2026-10-15T11:28:54.215Z",
          "publisher_identity": {
            "publisher_id": "SceneWeaver official studio",
            "source_url": "https://www.sceneweaver.ai/originals/vows-in-the-margins--a256TBY0z5KIOtyFpivW",
            "locator": "Exact official work production declaration",
            "excerpt": "This show was made with SceneWeaver.",
            "content_sha256": "b1ec136af03cd71bee788ca490097ae6ed85cc0bfa811954c9dc9c0828d6f441",
            "observed_at": "2026-10-15T11:28:54.215Z"
          },
          "publication_membership": {
            "show_id": "a256TBY0z5KIOtyFpivW",
            "show_url": "https://www.sceneweaver.ai/originals/vows-in-the-margins--a256TBY0z5KIOtyFpivW",
            "publication_id": "esif24KKCd7p4Quqqbt8",
            "episode_number": 1,
            "membership_html_sha256": "b1ec136af03cd71bee788ca490097ae6ed85cc0bfa811954c9dc9c0828d6f441"
          }
        },
        {
          "schema_version": "classification-evidence-v2",
          "status": "confirmed",
          "subject": {
            "id": "sceneweaver:und:esif24KKCd7p4Quqqbt8",
            "platform": "sceneweaver",
            "work_id": "esif24KKCd7p4Quqqbt8",
            "language": "und",
            "original_title": "A Bride Finds A Hidden Message In",
            "media_version": "sceneweaver-public-descriptor-v1:b4978e57694b2bc013e68c48fdf519461faad84dad00b2b81126a8db7825b4ae",
            "entry_url": "https://www.sceneweaver.ai/watch/esif24KKCd7p4Quqqbt8",
            "edition": "public_release_unspecified"
          },
          "verified_at": "2026-10-15T11:55:07.810Z",
          "verified_by": "/root + /root/v13_media_review",
          "scope": "exact_work_version",
          "id": "scene-playback-esif24KKCd7p4Quqqbt8",
          "kind": "official_playback_review",
          "source_kind": "official_player",
          "review_scope": "actual_main_program",
          "review_method": "sampled_frames",
          "source_url": "https://www.sceneweaver.ai/watch/esif24KKCd7p4Quqqbt8",
          "locator": "Exact official player sample at 3.395926 seconds; video URI hash equals captured descriptor.video",
          "excerpt": "Sampled official player evidence only; no full episode viewing or audio-language assertion.",
          "content_sha256": "d9a6e5c8c639af2342094309f5f00410a6cd0939690120155ab636c7bb7fe837",
          "observed_at": "2026-10-15T11:44:32.874Z",
          "provenance": {
            "watch_html_sha256": "aa0ae1236851284995b32c5483bdb62092fe21ad9d73725f43b77feb41ee84b1",
            "frame_sha256": "022ca7bc60fc7f83c154fde5c49c4250946cdcdc56cfc51a4db26dd6e02f69ef",
            "primary_review_sha256": "a7d9671d29aed1cdff95c7258ad390a762dfeb7bcf1a223c5f6c19a774cfad52",
            "partner_review_sha256": "9ed3a303389ddb2609ee9d08a98335645ae3514e28528b30ffec1731249a96e6",
            "combined_review_sha256": "ba8394153a5cdb2c781d6e4632d536cdf7923dac6e9c082d9090d1f33738475a",
            "pre_post_consistency": "verified"
          },
          "playback": {
            "entry_url": "https://www.sceneweaver.ai/watch/esif24KKCd7p4Quqqbt8",
            "media_version": "sceneweaver-public-descriptor-v1:b4978e57694b2bc013e68c48fdf519461faad84dad00b2b81126a8db7825b4ae",
            "edition": "public_release_unspecified",
            "media_reference": {
              "url": "https://storage.googleapis.com/sceneweaver-pro-assets/renders/2bg7aee7w5.mp4",
              "sha256": "3e36d043d2378770e6c7ed502a9c4d04ba6ebebea351972f69d62b4dcc9e7173",
              "hash_kind": "url_string_sha256"
            },
            "duration_seconds": 32.042667,
            "catalogue_declared_duration_seconds": 20,
            "duration_mismatch_unresolved": true,
            "audio_language": "unknown",
            "continuous_playback_review": false,
            "samples": [
              {
                "at_seconds": 3.395926,
                "frame_sha256": "022ca7bc60fc7f83c154fde5c49c4250946cdcdc56cfc51a4db26dd6e02f69ef",
                "review_sha256": "ba8394153a5cdb2c781d6e4632d536cdf7923dac6e9c082d9090d1f33738475a",
                "visual_medium": "photoreal_human_style",
                "narrative_kind": "narrative_drama",
                "visual_basis": "Actual sample shows a photoreal bride holding paper and touching her forehead in a wedding-dress room. Independent review: Actual sample shows a photoreal woman in bridal clothing holding a paper and touching her forehead, with realistic human face, arms and wedding-dress shop materials.",
                "narrative_basis": "Exact official synopsis describes a hidden message in wedding vows before marriage; the bride and paper scene support narrative action, within sampled scope. Independent review: Exact official EP.1 identity and hidden-message-in-wedding-vows synopsis match the staged bride, paper and concerned action. Sampled narrative classification only.",
                "geometry": {
                  "display": {
                    "width": 1080,
                    "height": 1920
                  },
                  "player": {
                    "height": 720,
                    "width": 405
                  },
                  "effective": {
                    "height": 720,
                    "width": 405
                  },
                  "css_crop": false,
                  "metadata_status": "not_normally_available",
                  "encoded": null,
                  "metadata": null,
                  "note": "videoWidth/videoHeight support natural displayed dimensions. Encoded width, rotation and SAR were not obtained and must not be invented.",
                  "composition": "native_frame"
                }
              }
            ]
          }
        }
      ]
    },
    {
      "schema_version": "classification-record-v1",
      "id": "scene-classification-kGS2VvVqBzaKLJROEguA",
      "policy_version": "ai-photoreal-portrait-narrative-v2",
      "status": "confirmed",
      "subject": {
        "id": "sceneweaver:und:kGS2VvVqBzaKLJROEguA",
        "platform": "sceneweaver",
        "work_id": "kGS2VvVqBzaKLJROEguA",
        "language": "und",
        "original_title": "The Throneless Heir",
        "media_version": "sceneweaver-public-descriptor-v1:3ac310440fb8bf5b3503e41e4a2d277dbd16d302f71a9a0660e725c4eb31c01b",
        "entry_url": "https://www.sceneweaver.ai/watch/kGS2VvVqBzaKLJROEguA",
        "edition": "public_release_unspecified"
      },
      "verified_at": "2026-10-15T11:55:07.810Z",
      "verified_by": "/root + /root/v13_media_review",
      "supersedes_ref": null,
      "decisions": {
        "production_method": {
          "value": "ai_generated_core_visuals",
          "status": "confirmed",
          "evidence_refs": [
            "scene-production-kGS2VvVqBzaKLJROEguA"
          ]
        },
        "visual_medium": {
          "value": "animation",
          "status": "confirmed",
          "evidence_refs": [
            "scene-playback-kGS2VvVqBzaKLJROEguA"
          ]
        },
        "orientation": {
          "value": "portrait",
          "status": "confirmed",
          "evidence_refs": [
            "scene-playback-kGS2VvVqBzaKLJROEguA"
          ]
        },
        "narrative_kind": {
          "value": "unknown",
          "status": "unknown",
          "evidence_refs": []
        }
      },
      "evidence": [
        {
          "schema_version": "classification-evidence-v1",
          "status": "confirmed",
          "subject": {
            "id": "sceneweaver:und:kGS2VvVqBzaKLJROEguA",
            "platform": "sceneweaver",
            "work_id": "kGS2VvVqBzaKLJROEguA",
            "language": "und",
            "original_title": "The Throneless Heir",
            "media_version": "sceneweaver-public-descriptor-v1:3ac310440fb8bf5b3503e41e4a2d277dbd16d302f71a9a0660e725c4eb31c01b",
            "entry_url": "https://www.sceneweaver.ai/watch/kGS2VvVqBzaKLJROEguA",
            "edition": "public_release_unspecified"
          },
          "verified_at": "2026-10-15T11:55:07.810Z",
          "verified_by": "/root + /root/v13_media_review",
          "scope": "exact_work_version",
          "id": "scene-production-kGS2VvVqBzaKLJROEguA",
          "kind": "production_statement",
          "source_kind": "official_work_publisher",
          "statement_subject": "core_visual_production",
          "production_method": "ai_generated_core_visuals",
          "source_url": "https://www.sceneweaver.ai/originals/the-throneless-heir--XZeZoMQiUKcEiuiq8FSy",
          "locator": "Flight main / specific show production section; declared EP.1 membership",
          "excerpt": "Script, cast, design, shots, render — produced end-to-end in the same studio you can use today.",
          "content_sha256": "b435f04ea0beb83d8923e62cb47e40357dd7c12238e7edbe146af66c9a558368",
          "source_original_sha256": "b435f04ea0beb83d8923e62cb47e40357dd7c12238e7edbe146af66c9a558368",
          "observed_at": "2026-10-15T11:28:55.474Z",
          "publisher_identity": {
            "publisher_id": "SceneWeaver official studio",
            "source_url": "https://www.sceneweaver.ai/originals/the-throneless-heir--XZeZoMQiUKcEiuiq8FSy",
            "locator": "Exact official work production declaration",
            "excerpt": "This show was made with SceneWeaver.",
            "content_sha256": "b435f04ea0beb83d8923e62cb47e40357dd7c12238e7edbe146af66c9a558368",
            "observed_at": "2026-10-15T11:28:55.474Z"
          },
          "publication_membership": {
            "show_id": "XZeZoMQiUKcEiuiq8FSy",
            "show_url": "https://www.sceneweaver.ai/originals/the-throneless-heir--XZeZoMQiUKcEiuiq8FSy",
            "publication_id": "kGS2VvVqBzaKLJROEguA",
            "episode_number": 1,
            "membership_html_sha256": "b435f04ea0beb83d8923e62cb47e40357dd7c12238e7edbe146af66c9a558368"
          }
        },
        {
          "schema_version": "classification-evidence-v2",
          "status": "confirmed",
          "subject": {
            "id": "sceneweaver:und:kGS2VvVqBzaKLJROEguA",
            "platform": "sceneweaver",
            "work_id": "kGS2VvVqBzaKLJROEguA",
            "language": "und",
            "original_title": "The Throneless Heir",
            "media_version": "sceneweaver-public-descriptor-v1:3ac310440fb8bf5b3503e41e4a2d277dbd16d302f71a9a0660e725c4eb31c01b",
            "entry_url": "https://www.sceneweaver.ai/watch/kGS2VvVqBzaKLJROEguA",
            "edition": "public_release_unspecified"
          },
          "verified_at": "2026-10-15T11:55:07.810Z",
          "verified_by": "/root + /root/v13_media_review",
          "scope": "exact_work_version",
          "id": "scene-playback-kGS2VvVqBzaKLJROEguA",
          "kind": "official_playback_review",
          "source_kind": "official_player",
          "review_scope": "actual_main_program",
          "review_method": "sampled_frames",
          "source_url": "https://www.sceneweaver.ai/watch/kGS2VvVqBzaKLJROEguA",
          "locator": "Exact official player sample at 3.387055 seconds; video URI hash equals captured descriptor.video",
          "excerpt": "Sampled official player evidence only; no full episode viewing or audio-language assertion.",
          "content_sha256": "b75a8cf9b41bc1fd67ff17280d2f2def03e8ceee7e99f235e0ce38858fecac13",
          "observed_at": "2026-10-15T11:44:50.850Z",
          "provenance": {
            "watch_html_sha256": "2f78177b084c84b6a75f149c15d6aa805f19ef6f12c401c7f8f58de3eb4cf2d4",
            "frame_sha256": "2363e914f6407dbd0cb335e473d07d903a6d5cc5674f258043c6e58325da0549",
            "primary_review_sha256": "a7d9671d29aed1cdff95c7258ad390a762dfeb7bcf1a223c5f6c19a774cfad52",
            "partner_review_sha256": "9ed3a303389ddb2609ee9d08a98335645ae3514e28528b30ffec1731249a96e6",
            "combined_review_sha256": "ca46d3efe609d6fe44ac67fc9da2b6e94ba6cc8acb68735555542a2c48f1b1ff",
            "pre_post_consistency": "verified"
          },
          "playback": {
            "entry_url": "https://www.sceneweaver.ai/watch/kGS2VvVqBzaKLJROEguA",
            "media_version": "sceneweaver-public-descriptor-v1:3ac310440fb8bf5b3503e41e4a2d277dbd16d302f71a9a0660e725c4eb31c01b",
            "edition": "public_release_unspecified",
            "media_reference": {
              "url": "https://storage.googleapis.com/sceneweaver-pro-assets/renders/wix9015msd.mp4",
              "sha256": "705d550872c3698a807f5f545d567384f3957734dd835d43438cda05a290f354",
              "hash_kind": "url_string_sha256"
            },
            "duration_seconds": 24.042667,
            "catalogue_declared_duration_seconds": 24,
            "duration_mismatch_unresolved": false,
            "audio_language": "unknown",
            "continuous_playback_review": false,
            "samples": [
              {
                "at_seconds": 3.387055,
                "frame_sha256": "2363e914f6407dbd0cb335e473d07d903a6d5cc5674f258043c6e58325da0549",
                "review_sha256": "ca46d3efe609d6fe44ac67fc9da2b6e94ba6cc8acb68735555542a2c48f1b1ff",
                "visual_medium": "animation",
                "narrative_kind": "unknown",
                "visual_basis": "Actual sample has explicit drawn character outlines and watercolor/illustration environments, supporting animation rather than photoreal human style. Independent review: Actual sample is visibly a drawn illustration: outlined and shaded human characters, stylized hair, painterly watercolour-like shelves, bottles and light rays. It is not photoreal human style.",
                "narrative_basis": "Exact official description contains genre labels only; this character-interaction frame is insufficient to establish narrative scope. Leave narrative unknown and exclude from the human main board. Independent review: The available exact publication description is only Fantasy / Midnight Noir / Ensemble / Cliffhanger-heavy. A single illustrated interaction does not sufficiently resolve narrative-drama versus another illustrated clip purpose. Preserve unknown and do not fabricate drama to satisfy schema.",
                "geometry": {
                  "display": {
                    "width": 1080,
                    "height": 1920
                  },
                  "player": {
                    "height": 720,
                    "width": 405
                  },
                  "effective": {
                    "height": 720,
                    "width": 405
                  },
                  "css_crop": false,
                  "metadata_status": "not_normally_available",
                  "encoded": null,
                  "metadata": null,
                  "note": "videoWidth/videoHeight support natural displayed dimensions. Encoded width, rotation and SAR were not obtained and must not be invented.",
                  "composition": "native_frame"
                }
              }
            ]
          }
        }
      ]
    },
    {
      "schema_version": "classification-record-v1",
      "id": "scene-classification-4eECoO8sFXsqVMyVHxF2",
      "policy_version": "ai-photoreal-portrait-narrative-v2",
      "status": "confirmed",
      "subject": {
        "id": "sceneweaver:und:4eECoO8sFXsqVMyVHxF2",
        "platform": "sceneweaver",
        "work_id": "4eECoO8sFXsqVMyVHxF2",
        "language": "und",
        "original_title": "A wedding photographer keeps capturing the same",
        "media_version": "sceneweaver-public-descriptor-v1:eb2afde73ed9004175ae2acbe963b237cfaa2165796d36739ff59506ba79dfab",
        "entry_url": "https://www.sceneweaver.ai/watch/4eECoO8sFXsqVMyVHxF2",
        "edition": "public_release_unspecified"
      },
      "verified_at": "2026-10-15T11:55:07.810Z",
      "verified_by": "/root + /root/v13_media_review",
      "supersedes_ref": null,
      "decisions": {
        "production_method": {
          "value": "ai_generated_core_visuals",
          "status": "confirmed",
          "evidence_refs": [
            "scene-production-4eECoO8sFXsqVMyVHxF2"
          ]
        },
        "visual_medium": {
          "value": "photoreal_human_style",
          "status": "confirmed",
          "evidence_refs": [
            "scene-playback-4eECoO8sFXsqVMyVHxF2"
          ]
        },
        "orientation": {
          "value": "portrait",
          "status": "confirmed",
          "evidence_refs": [
            "scene-playback-4eECoO8sFXsqVMyVHxF2"
          ]
        },
        "narrative_kind": {
          "value": "narrative_drama",
          "status": "confirmed",
          "evidence_refs": [
            "scene-playback-4eECoO8sFXsqVMyVHxF2"
          ]
        }
      },
      "evidence": [
        {
          "schema_version": "classification-evidence-v1",
          "status": "confirmed",
          "subject": {
            "id": "sceneweaver:und:4eECoO8sFXsqVMyVHxF2",
            "platform": "sceneweaver",
            "work_id": "4eECoO8sFXsqVMyVHxF2",
            "language": "und",
            "original_title": "A wedding photographer keeps capturing the same",
            "media_version": "sceneweaver-public-descriptor-v1:eb2afde73ed9004175ae2acbe963b237cfaa2165796d36739ff59506ba79dfab",
            "entry_url": "https://www.sceneweaver.ai/watch/4eECoO8sFXsqVMyVHxF2",
            "edition": "public_release_unspecified"
          },
          "verified_at": "2026-10-15T11:55:07.810Z",
          "verified_by": "/root + /root/v13_media_review",
          "scope": "exact_work_version",
          "id": "scene-production-4eECoO8sFXsqVMyVHxF2",
          "kind": "production_statement",
          "source_kind": "official_work_publisher",
          "statement_subject": "core_visual_production",
          "production_method": "ai_generated_core_visuals",
          "source_url": "https://www.sceneweaver.ai/originals/the-uninvited-frame--vbCvMvgM692A0qmQmzUw",
          "locator": "Flight main / specific show production section; declared EP.1 membership",
          "excerpt": "Script, cast, design, shots, render — produced end-to-end in the same studio you can use today.",
          "content_sha256": "216961f7d2085c08d8773b32a1eb253a09f3d0e7ebb2909448e4093cbcaf3101",
          "source_original_sha256": "216961f7d2085c08d8773b32a1eb253a09f3d0e7ebb2909448e4093cbcaf3101",
          "observed_at": "2026-10-15T11:28:57.092Z",
          "publisher_identity": {
            "publisher_id": "SceneWeaver official studio",
            "source_url": "https://www.sceneweaver.ai/originals/the-uninvited-frame--vbCvMvgM692A0qmQmzUw",
            "locator": "Exact official work production declaration",
            "excerpt": "This show was made with SceneWeaver.",
            "content_sha256": "216961f7d2085c08d8773b32a1eb253a09f3d0e7ebb2909448e4093cbcaf3101",
            "observed_at": "2026-10-15T11:28:57.092Z"
          },
          "publication_membership": {
            "show_id": "vbCvMvgM692A0qmQmzUw",
            "show_url": "https://www.sceneweaver.ai/originals/the-uninvited-frame--vbCvMvgM692A0qmQmzUw",
            "publication_id": "4eECoO8sFXsqVMyVHxF2",
            "episode_number": 1,
            "membership_html_sha256": "216961f7d2085c08d8773b32a1eb253a09f3d0e7ebb2909448e4093cbcaf3101"
          }
        },
        {
          "schema_version": "classification-evidence-v2",
          "status": "confirmed",
          "subject": {
            "id": "sceneweaver:und:4eECoO8sFXsqVMyVHxF2",
            "platform": "sceneweaver",
            "work_id": "4eECoO8sFXsqVMyVHxF2",
            "language": "und",
            "original_title": "A wedding photographer keeps capturing the same",
            "media_version": "sceneweaver-public-descriptor-v1:eb2afde73ed9004175ae2acbe963b237cfaa2165796d36739ff59506ba79dfab",
            "entry_url": "https://www.sceneweaver.ai/watch/4eECoO8sFXsqVMyVHxF2",
            "edition": "public_release_unspecified"
          },
          "verified_at": "2026-10-15T11:55:07.810Z",
          "verified_by": "/root + /root/v13_media_review",
          "scope": "exact_work_version",
          "id": "scene-playback-4eECoO8sFXsqVMyVHxF2",
          "kind": "official_playback_review",
          "source_kind": "official_player",
          "review_scope": "actual_main_program",
          "review_method": "sampled_frames",
          "source_url": "https://www.sceneweaver.ai/watch/4eECoO8sFXsqVMyVHxF2",
          "locator": "Exact official player sample at 3.427343 seconds; video URI hash equals captured descriptor.video",
          "excerpt": "Sampled official player evidence only; no full episode viewing or audio-language assertion.",
          "content_sha256": "30f3ee66b6f5600915982320e833095559cff008dd862206634be3f985a38d23",
          "observed_at": "2026-10-15T11:45:05.479Z",
          "provenance": {
            "watch_html_sha256": "3edaed4c31e8de4986962de7dda483a5d07fd6ff527bc3bd1c5621817d26e1d3",
            "frame_sha256": "cf3a243bbbcb4020556610acfc654721bd708a36e35b344b09c6cb76b339ffab",
            "primary_review_sha256": "a7d9671d29aed1cdff95c7258ad390a762dfeb7bcf1a223c5f6c19a774cfad52",
            "partner_review_sha256": "9ed3a303389ddb2609ee9d08a98335645ae3514e28528b30ffec1731249a96e6",
            "combined_review_sha256": "2470e007c301f396e0bd9f8a3adf64b4dbd34e6c948d453149714b52f17dd559",
            "pre_post_consistency": "verified"
          },
          "playback": {
            "entry_url": "https://www.sceneweaver.ai/watch/4eECoO8sFXsqVMyVHxF2",
            "media_version": "sceneweaver-public-descriptor-v1:eb2afde73ed9004175ae2acbe963b237cfaa2165796d36739ff59506ba79dfab",
            "edition": "public_release_unspecified",
            "media_reference": {
              "url": "https://storage.googleapis.com/sceneweaver-pro-assets/renders/fj5ipssiyz.mp4",
              "sha256": "8add06ee7098afcf4791ee0f5167fc48196adaa97657e8f3cb800c434e92c51d",
              "hash_kind": "url_string_sha256"
            },
            "duration_seconds": 18.048,
            "catalogue_declared_duration_seconds": 18,
            "duration_mismatch_unresolved": false,
            "audio_language": "unknown",
            "continuous_playback_review": false,
            "samples": [
              {
                "at_seconds": 3.427343,
                "frame_sha256": "cf3a243bbbcb4020556610acfc654721bd708a36e35b344b09c6cb76b339ffab",
                "review_sha256": "2470e007c301f396e0bd9f8a3adf64b4dbd34e6c948d453149714b52f17dd559",
                "visual_medium": "photoreal_human_style",
                "narrative_kind": "narrative_drama",
                "visual_basis": "Actual sample shows a photoreal woman photographer with a phone and photos amid wedding guests. High-contrast cinematic grading alone does not make this animation. Independent review: Actual sample shows a woman photographer holding a phone and a photo sheet in a wedding tent, with human skin, hair, hands, fabric, hanging bulbs and background guests rendered photoreal. High-contrast cinematic lighting and stylization do not by themselves make the image drawn animation.",
                "narrative_basis": "Exact official synopsis describes a recurring stranger in wedding photographs leaving notes; the photographed evidence and enacted photographer scene support sampled narrative classification. Independent review: Exact official EP.1 identity and wedding-photographer/stranger-in-photos synopsis match the enacted photographer and photos in the sampled scene. Not a complete episode or plot review.",
                "geometry": {
                  "display": {
                    "width": 1080,
                    "height": 1920
                  },
                  "player": {
                    "height": 720,
                    "width": 405
                  },
                  "effective": {
                    "height": 720,
                    "width": 405
                  },
                  "css_crop": false,
                  "metadata_status": "not_normally_available",
                  "encoded": null,
                  "metadata": null,
                  "note": "videoWidth/videoHeight support natural displayed dimensions. Encoded width, rotation and SAR were not obtained and must not be invented.",
                  "composition": "native_frame"
                }
              }
            ]
          }
        }
      ]
    }
  ]
});
