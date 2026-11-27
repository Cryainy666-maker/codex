"""Actual render files and malformed batch inputs; no native page/creative acceptance."""
import base64
import copy
import io
import json
import struct
import subprocess
import sys
import unittest
import zlib
from pathlib import Path

import test_delivery_contract as delivery

w = delivery.w
JPEG = {key: base64.b64decode(value) for key, value in {'baseline': '/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/2wBDAQkJCQwLDBgNDRgyIRwhMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjL/wAARCAACAAMDASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx8vP09fb3+Pn6/8QAHwEAAwEBAQEBAQEBAQAAAAAAAAECAwQFBgcICQoL/8QAtREAAgECBAQDBAcFBAQAAQJ3AAECAxEEBSExBhJBUQdhcRMiMoEIFEKRobHBCSMzUvAVYnLRChYkNOEl8RcYGRomJygpKjU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6goOEhYaHiImKkpOUlZaXmJmaoqOkpaanqKmqsrO0tba3uLm6wsPExcbHyMnK0tPU1dbX2Nna4uPk5ebn6Onq8vP09fb3+Pn6/9oADAMBAAIRAxEAPwD5/ooooA//2Q==', 'progressive': '/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/2wBDAQkJCQwLDBgNDRgyIRwhMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjL/wgARCAACAAMDASIAAhEBAxEB/8QAFQABAQAAAAAAAAAAAAAAAAAAAAf/xAAUAQEAAAAAAAAAAAAAAAAAAAAA/9oADAMBAAIQAxAAAAGfg//EABQQAQAAAAAAAAAAAAAAAAAAAAD/2gAIAQEAAQUCf//EABQRAQAAAAAAAAAAAAAAAAAAAAD/2gAIAQMBAT8Bf//EABQRAQAAAAAAAAAAAAAAAAAAAAD/2gAIAQIBAT8Bf//EABQQAQAAAAAAAAAAAAAAAAAAAAD/2gAIAQEABj8Cf//EABQQAQAAAAAAAAAAAAAAAAAAAAD/2gAIAQEAAT8hf//aAAwDAQACAAMAAAAQA//EABQRAQAAAAAAAAAAAAAAAAAAAAD/2gAIAQMBAT8Qf//EABQRAQAAAAAAAAAAAAAAAAAAAAD/2gAIAQIBAT8Qf//EABQQAQAAAAAAAAAAAAAAAAAAAAD/2gAIAQEAAT8Qf//Z', 'gray': '/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/wAALCAACAAMBAREA/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx8vP09fb3+Pn6/9oACAEBAAA/APn+v//Z', 'cmyk': '/9j/7gAOQWRvYmUAZAAAAAAA/9sAQwAIBgYHBgUIBwcHCQkICgwUDQwLCwwZEhMPFB0aHx4dGhwcICQuJyAiLCMcHCg3KSwwMTQ0NB8nOT04MjwuMzQy/8AAFAgAAgADBEMRAE0RAFkRAEsRAP/EAB8AAAEFAQEBAQEBAAAAAAAAAAABAgMEBQYHCAkKC//EALUQAAIBAwMCBAMFBQQEAAABfQECAwAEEQUSITFBBhNRYQcicRQygZGhCCNCscEVUtHwJDNicoIJChYXGBkaJSYnKCkqNDU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6g4SFhoeIiYqSk5SVlpeYmZqio6Slpqeoqaqys7S1tre4ubrCw8TFxsfIycrS09TV1tfY2drh4uPk5ebn6Onq8fLz9PX29/j5+v/aAA4EQwBNAFkASwAAPwD3+vf69/r3+v/Z'}.items()}
SIGNATURE = b"\x89PNG\r\n\x1a\n"


def chunk(kind, payload):
    return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", zlib.crc32(kind + payload) & 0xffffffff)


def png(width=3, height=2, depth=8, color=6, interlace=0, raw=None, compressed=None, split=False):
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[color]
    passes = [(width, height)]
    if interlace:
        passes = [(max(0, (width-x+dx-1)//dx), max(0, (height-y+dy-1)//dy))
                  for x, y, dx, dy in ((0,0,8,8),(4,0,8,8),(0,4,4,8),(2,0,4,4),(0,2,2,4),(1,0,2,2),(0,1,1,2))]
    if raw is None:
        raw = b"".join((b"\x00" * (1 + (pw*channels*depth+7)//8))*ph for pw,ph in passes if pw and ph)
    data = zlib.compress(raw) if compressed is None else compressed
    header = struct.pack(">IIBBBBB", width, height, depth, color, 0, 0, interlace)
    parts = [chunk(b"IHDR", header)]
    if color == 3:
        parts.append(chunk(b"PLTE", b"\x00\x00\x00\xff\xff\xff"))
    if split:
        mid = len(data)//2
        parts += [chunk(b"IDAT", data[:mid]), chunk(b"IDAT", data[mid:])]
    else:
        parts.append(chunk(b"IDAT", data))
    return SIGNATURE + b"".join(parts) + chunk(b"IEND", b"")


def jpeg_scans(data):
    """Locate scans in these actual encoded fixtures, respecting byte stuffing."""
    scans, position = [], 0
    while True:
        start = data.find(b"\xff\xda", position)
        if start < 0:
            return scans
        header_end = start + 2 + struct.unpack_from(">H", data, start + 2)[0]
        position = header_end
        while position < len(data):
            if data[position] != 0xff:
                position += 1
                continue
            boundary = position
            while data[position] == 0xff:
                position += 1
            code = data[position]
            if code == 0 or 0xd0 <= code <= 0xd7 or code == 1:
                position += 1
                continue
            scans.append((start, header_end, boundary))
            break


class RenderImageIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.fixture = delivery.DeliveryRegressionTests()
        self.fixture.setUp()
        self.fixture.word_pair()
        self.p, self.path, self.root = self.fixture.p, self.fixture.path, self.fixture.root

    def tearDown(self):
        self.fixture.tearDown()

    def image_errors(self, data, suffix="png"):
        body = w.read_json(self.root/"reviews/documents.json")
        relative = "work/render-probe." + suffix
        path = self.root/relative
        path.write_bytes(data)
        body["documents"][0]["render"]["pages"][0].update(path=relative, sha256=w.file_hash(path))
        self.fixture.f.write("reviews/documents.json", body)
        self.p["delivery_contract"]["document_review"]["sha256"] = w.file_hash(self.root/"reviews/documents.json")
        inspector = w.Check(self.p, self.path, "delivery")
        inspector.document_review(self.p["delivery_contract"]["document_review"], {"outputs/es.docx", "outputs/bi.docx"})
        return {e["code"] for e in inspector.errors}

    def reject(self, data, suffix="png"):
        self.assertIn("DELIVERY_RENDER_IMAGE", self.image_errors(data, suffix))

    def test_real_png_modes_and_adam7_remain_valid(self):
        for depth,color in ((8,6),(16,6),(8,2),(16,2),(1,0),(2,0),(4,0),(8,0),(16,0),(8,4),(16,4),(2,3)):
            with self.subTest(depth=depth,color=color):
                self.assertEqual(self.image_errors(png(depth=depth,color=color)), set())
        self.assertEqual(self.image_errors(png(9,9,interlace=1)), set())

    def test_split_idat_and_ancillary_chunks_remain_valid(self):
        data=png(split=True).replace(chunk(b"IEND",b""),chunk(b"tEXt",b"label\x00fixture")+chunk(b"IEND",b""))
        self.assertEqual(self.image_errors(data),set())

    def test_real_jpeg_baseline_progressive_gray_and_cmyk_remain_valid(self):
        for name,data in JPEG.items():
            with self.subTest(name=name):
                self.assertEqual(self.image_errors(data,"jpeg"),set())

    def test_header_only_png_is_not_page_evidence(self):
        self.reject(SIGNATURE)

    def test_png_needs_complete_chunks_and_image_data(self):
        data=png()
        for damaged in (data[:-1],data[:-12],data[:33]+data[-12:],data+b"trailing"):
            with self.subTest(size=len(damaged)):
                self.reject(damaged)

    def test_png_crc_corruption_is_rejected(self):
        data=bytearray(png());data[-17]^=1
        self.reject(bytes(data))

    def test_png_valid_crc_does_not_hide_bad_deflate_or_row_length(self):
        for data in (png(compressed=b"not zlib"), png(raw=b"\x00"), png(raw=b"\x00"*1000),png(raw=b"\x05"+b"\x00"*12+b"\x00"*13)):
            with self.subTest(size=len(data)):
                self.reject(data)

    def test_png_invalid_header_values_are_rejected(self):
        data=png()
        for width,height,depth,color,method,filtering,interlace in ((0,2,8,6,0,0,0),(3,0,8,6,0,0,0),(3,2,3,6,0,0,0),(3,2,8,1,0,0,0),(3,2,8,6,1,0,0),(3,2,8,6,0,1,0),(3,2,8,6,0,0,2)):
            h=struct.pack(">IIBBBBB",width,height,depth,color,method,filtering,interlace)
            self.reject(data[:8]+chunk(b"IHDR",h)+data[33:])

    def test_palette_must_precede_pixels(self):
        data=png(color=3,depth=2)
        palette=chunk(b"PLTE",b"\x00\x00\x00\xff\xff\xff")
        self.reject(data.replace(palette,b""))
        self.reject(data.replace(palette,b"").replace(chunk(b"IEND",b""),palette+chunk(b"IEND",b"")))

    def test_jpeg_needs_frame_scan_and_end(self):
        data=JPEG["baseline"]
        sos=data.index(b"\xff\xda")
        for damaged in (b"\xff\xd8\xff\xe0",b"\xff\xd8\xff\xd9",data[:-2],data[:sos]+b"\xff\xd9",data[:20]):
            with self.subTest(size=len(damaged)):
                self.reject(damaged,"jpg")

    def test_jpeg_segment_length_overrun_is_rejected(self):
        data=bytearray(JPEG["baseline"]);data[4:6]=b"\xff\xff"
        self.reject(bytes(data),"jpg")

    def test_progressive_jpeg_empty_last_scan_is_rejected(self):
        data=JPEG["progressive"]
        at=data.rindex(b"\xff\xda")
        length=struct.unpack_from(">H",data,at+2)[0]
        self.reject(data[:at+2+length]+b"\xff\xd9","jpg")

    def test_sequential_jpeg_requires_full_band_without_approximation(self):
        data = JPEG["baseline"]
        _, header_end, _ = jpeg_scans(data)[0]
        for parameters in (b"\x01\x3f\x00", b"\x00\x3f\x11", b"\x00\x00\x00"):
            with self.subTest(parameters=parameters.hex()):
                self.reject(data[:header_end-3] + parameters + data[header_end:], "jpg")

    def test_progressive_scan_ranges_and_predecessors_are_required(self):
        data = JPEG["progressive"]
        scans = jpeg_scans(data)
        damaged = []
        for index in (0, 5):
            start, _, end = scans[index]
            damaged.append(data[:start] + data[end:])
        _, dc_end, _ = scans[0]
        for parameters in (b"\x00\x01\x01", b"\x01\x3f\x01"):
            damaged.append(data[:dc_end-3] + parameters + data[dc_end:])
        _, refine_end, _ = scans[-1]
        damaged.append(data[:refine_end-1] + b"\x20" + data[refine_end:])
        start, _, end = scans[1]
        damaged.append(data[:end] + data[start:end] + data[end:])
        for index, value in enumerate(damaged):
            with self.subTest(case=index):
                self.reject(value, "jpg")

    def test_jpeg_cannot_end_before_all_frame_components_have_data(self):
        data = JPEG["baseline"]
        start, header_end, _ = jpeg_scans(data)[0]
        single = b"\xff\xda\x00\x08\x01" + data[start+5:start+7] + b"\x00\x3f\x00"
        self.reject(data[:start] + single + data[header_end:], "jpg")

    def test_valid_progressive_coarse_and_dc_only_images_remain_valid(self):
        data = JPEG["progressive"]
        scans = jpeg_scans(data)
        for value in (data[:scans[-1][0]] + b"\xff\xd9", data[:scans[0][2]] + b"\xff\xd9"):
            self.assertEqual(self.image_errors(value, "jpg"), set())

    def test_suffix_must_match_actual_image_format(self):
        self.reject(JPEG["baseline"],"png")
        self.reject(png(),"jpg")

    def test_current_valid_page_pair_can_still_pass_delivery_contract(self):
        self.fixture.finalize()
        self.assertEqual(w.check(self.p,self.path,"delivery")["status"],"RECORDS_CURRENT")

    def test_image_check_stays_readonly(self):
        self.assertEqual(self.image_errors(png()),set())
        files={p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        inspector=w.Check(self.p,self.path,"delivery")
        inspector.document_review(self.p["delivery_contract"]["document_review"],{"outputs/es.docx","outputs/bi.docx"})
        self.assertEqual(inspector.errors,[])
        self.assertEqual(files,{p:p.read_bytes() for p in files})


class BatchMalformedIdentityTests(unittest.TestCase):
    def setUp(self):
        self.f=delivery.base.WorkflowTests();self.f.setUp()

    def tearDown(self):
        self.f.tearDown()

    def run_batch(self,paths):
        return subprocess.run([sys.executable,"-B",str(delivery.base.SCRIPT),"batch",*map(str,paths),"--stage","plan"],
                              capture_output=True,text=True,encoding="utf-8")

    def test_deep_invalid_identity_keeps_both_valid_neighbors(self):
        for wrapper in ("array","object"):
            with self.subTest(wrapper=wrapper):
                left=self.f.root/"left.json";right=self.f.root/"right.json";bad=self.f.root/"bad.json"
                left.write_text(json.dumps(w.template("left","Synthetic left")),encoding="utf-8")
                right.write_text(json.dumps(w.template("right","Synthetic right")),encoding="utf-8")
                nested=("["*1400+"0"+"]"*1400) if wrapper=="array" else ('{"x":'*1400+"0"+"}"*1400)
                bad.write_text('{"project_id":'+nested+'}',encoding="utf-8")
                files={p:p.read_bytes() for p in (left,bad,right)}
                result=self.run_batch((left,bad,right))
                self.assertEqual(result.returncode,1,result.stderr)
                body=json.loads(result.stdout)
                self.assertEqual([x["status"] for x in body["projects"]],["PLANNING_PARTIAL","FAIL","PLANNING_PARTIAL"])
                self.assertIsNone(body["projects"][1].get("project_id"))
                self.assertNotIn("Traceback",result.stderr)
                self.assertEqual(files,{p:p.read_bytes() for p in files})

    def test_api_never_echoes_deep_bad_project_id_into_error_json(self):
        nested=0
        for _ in range(1400):nested=[nested]
        p=w.template("valid","Synthetic API");p["project_id"]=nested
        result=w.check(p,self.f.path,"plan")
        self.assertEqual(result["status"],"FAIL")
        self.assertIsNone(result["project_id"])
        self.assertIn("PROJECT_ID",{e["code"] for e in result["errors"]})
        json.dumps(result)

    def test_invalid_scalar_and_container_ids_are_bounded_and_fail(self):
        for identity in ([],{},None,True,7,1.5,"not a slug","a"*81):
            with self.subTest(type=type(identity).__name__):
                p=w.template("valid","Synthetic API");p["project_id"]=identity
                r=w.check(p,self.f.path,"plan")
                self.assertEqual(r["status"],"FAIL")
                self.assertIsNone(r["project_id"])
                json.dumps(r)

    def test_valid_duplicate_identity_still_reports_collision(self):
        paths=[]
        for n in (1,2):
            p=self.f.root/("same"+str(n)+".json")
            p.write_text(json.dumps(w.template("same","Synthetic duplicate")),encoding="utf-8");paths.append(p)
        r=self.run_batch(paths)
        self.assertEqual(r.returncode,1,r.stderr)
        self.assertIn("BATCH_PROJECT_COLLISION",{e["code"] for e in json.loads(r.stdout)["projects"][1]["errors"]})

    def test_nested_bad_scope_is_not_echoed_into_batch_output(self):
        good=self.f.root/"good.json";bad=self.f.root/"mode.json"
        good.write_text(json.dumps(w.template("good","Synthetic")),encoding="utf-8")
        encoded=json.dumps(w.template("badmode","Synthetic"))
        bad.write_text(encoded.replace('"mode": "planning"','"mode": '+'['*1400+'0'+']'*1400),encoding="utf-8")
        r=self.run_batch((bad,good))
        self.assertEqual(r.returncode,1,r.stderr)
        result=json.loads(r.stdout)
        self.assertEqual([p["status"] for p in result["projects"]],["FAIL","PLANNING_PARTIAL"])
        self.assertIsNone(result["projects"][0].get("scope_mode"))

    def test_status_deep_bad_identity_returns_json_error_not_traceback(self):
        bad=self.f.root/"status-bad.json"
        bad.write_text('{"project_id":'+'['*1400+'0'+']'*1400+'}',encoding="utf-8")
        r=subprocess.run([sys.executable,"-B",str(delivery.base.SCRIPT),"status",str(bad)],capture_output=True,text=True,encoding="utf-8")
        self.assertEqual(r.returncode,2)
        self.assertEqual(r.stdout,"")
        self.assertLess(len(r.stderr),1000)
        self.assertEqual(json.loads(r.stderr)["status"],"ERROR")
        self.assertNotIn("Traceback",r.stderr)


if __name__=="__main__":
    unittest.main()
