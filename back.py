#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
=====================================================
  BACKEND CHAT AI - DeepSeek R1 (via api.siputzx.my.id)
  untuk Termux
=====================================================
Cara pakai singkat (lihat README.md untuk lengkapnya):
  1. Jalankan file ini:  python back.py
     -> Otomatis dibikinkan file "config.json"
  2. (Opsional) Buka config.json, atur nama AI,
     nama kamu, kepribadian, dan kode akses.
  3. Buka front.html di browser HP kamu, lalu ngobrol!

TIDAK PERLU API KEY sama sekali, karena backend ini
memanggil endpoint publik gratis dari siputzx.my.id.

File ini SENGAJA cuma pakai library bawaan Python
(tidak perlu pip install apa-apa) supaya gampang
dijalankan di Termux tanpa drama error instalasi.
=====================================================
"""

import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
import urllib.request
import urllib.error
import urllib.parse

CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")

# API gratis, tidak perlu key. Kalau suatu saat endpoint ini pindah/berubah,
# cukup ganti nilai ini saja.
API_ENDPOINT = "https://api.siputzx.my.id/api/ai/deepseekr1"

# Nilai bawaan (default), otomatis dibuat kalau config.json belum ada.
# Semua ini BISA kamu ubah sendiri, baik lewat file config.json
# maupun lewat menu Personalisasi (ikon gear) di front.html
DEFAULT_CONFIG = {
    "nama_ai": "Nova",
    "nama_user": "Kamu",
    "kepribadian": "Kamu adalah asisten AI yang ramah, ceria, santai, dan suka membantu. Jawab dalam bahasa Indonesia yang santai tapi tetap sopan. Jangan bertele-tele kalau tidak perlu.",
    "kode_akses": "SXIELD1",
    "port": 8000
}


def load_config():
    """Baca config.json. Kalau belum ada, buatkan otomatis."""
    if not os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(DEFAULT_CONFIG, f, indent=2, ensure_ascii=False)
        print("=" * 55)
        print("[INFO] File config.json baru saja dibuat otomatis.")
        print("[INFO] Silakan atur nama AI / kepribadian di sana kalau mau,")
        print("       lalu jalankan ulang: python back.py")
        print("=" * 55)
    with open(CONFIG_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_config(cfg):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)


config = load_config()

# Riwayat chat disimpan sementara di memori (hilang kalau server dimatikan)
chat_sessions = {}


def build_system_prompt(cfg):
    return (
        f"Nama kamu adalah {cfg.get('nama_ai', 'AI')}. "
        f"{cfg.get('kepribadian', '')} "
        f"Kamu sedang mengobrol dengan seseorang bernama {cfg.get('nama_user', 'pengguna')}. "
        f"Selalu jawab sebagai {cfg.get('nama_ai', 'AI')}, jangan menyebut dirimu model bahasa, DeepSeek, atau AI buatan pihak lain."
    )


def build_full_prompt(messages, cfg):
    """
    Endpoint ini cuma terima satu 'prompt' teks tunggal (bukan array pesan
    seperti API chat pada umumnya), jadi riwayat obrolan kita gabungkan
    manual jadi satu teks transkrip supaya AI tetap 'ingat' konteks sebelumnya.
    """
    nama_user = cfg.get("nama_user", "User")
    nama_ai = cfg.get("nama_ai", "AI")

    if len(messages) <= 1:
        return messages[-1]["text"]

    lines = []
    for m in messages[:-1]:
        speaker = nama_user if m["role"] == "user" else nama_ai
        lines.append(f"{speaker}: {m['text']}")
    lines.append(f"{nama_user}: {messages[-1]['text']}")
    lines.append(f"{nama_ai}:")
    return "\n".join(lines)


def extract_reply(result):
    """
    Coba cari teks balasan dari berbagai kemungkinan struktur JSON yang umum
    dipakai API gratis semacam ini. Kalau API-nya ganti format suatu saat,
    biasanya cukup tambah nama key baru di sini.
    """
    if isinstance(result, str):
        return result.strip()

    if isinstance(result, dict):
        # Coba key umum di level atas
        for key in ["data", "result", "message", "response", "answer", "content", "output", "reply"]:
            if key in result and result[key]:
                val = result[key]
                if isinstance(val, str):
                    return val.strip()
                if isinstance(val, dict):
                    for k2 in ["message", "content", "text", "answer", "reply"]:
                        if k2 in val and isinstance(val[k2], str):
                            return val[k2].strip()
    return None


def call_ai(messages, cfg):
    """Kirim prompt + system persona ke endpoint DeepSeek R1 (siputzx.my.id)."""
    system_prompt = build_system_prompt(cfg)
    full_prompt = build_full_prompt(messages, cfg)

    params = {
        "prompt": full_prompt,
        "system": system_prompt,
        "temperature": "0.7"
    }
    url = f"{API_ENDPOINT}?{urllib.parse.urlencode(params)}"

    req = urllib.request.Request(
        url,
        method="GET",
        headers={"User-Agent": "Mozilla/5.0 (Termux ChatAI)"}
    )

    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            raw = resp.read().decode("utf-8", errors="ignore")
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="ignore")
        return None, f"Gagal menghubungi API (kode {e.code}): {err_body[:300]}"
    except urllib.error.URLError as e:
        return None, f"Tidak bisa konek ke internet: {e.reason}"
    except Exception as e:
        return None, f"Terjadi kesalahan tak terduga: {str(e)}"

    try:
        result = json.loads(raw)
    except Exception:
        # kalau bukan JSON, anggap saja itu teks balasan mentah
        return raw.strip(), None

    reply = extract_reply(result)
    if reply:
        return reply, None

    return None, f"Format balasan API tidak dikenali. Respons mentah: {raw[:500]}"


class Handler(BaseHTTPRequestHandler):
    def _set_headers(self, status=200):
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Access-Code")
        self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
        self.send_header("Access-Control-Allow-Private-Network", "true")
        self.end_headers()

    def _read_json_body(self):
        length = int(self.headers.get("Content-Length", 0) or 0)
        if length == 0:
            return {}
        body = self.rfile.read(length)
        try:
            return json.loads(body)
        except Exception:
            return None

    def do_OPTIONS(self):
        self._set_headers(204)

    def do_GET(self):
        if self.path == "/status":
            self._set_headers(200)
            self.wfile.write(json.dumps({
                "status": "ok",
                "nama_ai": config.get("nama_ai"),
                "nama_user": config.get("nama_user"),
            }).encode("utf-8"))
        else:
            self._set_headers(404)
            self.wfile.write(json.dumps({"error": "not found"}).encode("utf-8"))

    def do_POST(self):
        global config

        if self.path == "/chat":
            data = self._read_json_body()
            if data is None:
                self._set_headers(400)
                self.wfile.write(json.dumps({"error": "Format JSON tidak valid"}).encode("utf-8"))
                return

            session_id = data.get("session_id", "default")
            user_message = (data.get("message") or "").strip()
            if not user_message:
                self._set_headers(400)
                self.wfile.write(json.dumps({"error": "Pesan kosong"}).encode("utf-8"))
                return

            history = chat_sessions.setdefault(session_id, [])
            history.append({"role": "user", "text": user_message})

            reply, error = call_ai(history, config)

            if error:
                history.pop()  # jangan simpan pesan yang gagal dijawab
                self._set_headers(500)
                self.wfile.write(json.dumps({"error": error}).encode("utf-8"))
                return

            history.append({"role": "model", "text": reply})
            self._set_headers(200)
            self.wfile.write(json.dumps({"reply": reply}).encode("utf-8"))

        elif self.path == "/reset":
            data = self._read_json_body() or {}
            session_id = data.get("session_id", "default")
            chat_sessions[session_id] = []
            self._set_headers(200)
            self.wfile.write(json.dumps({"status": "reset"}).encode("utf-8"))

        elif self.path == "/verifikasi-kode":
            data = self._read_json_body() or {}
            kode_yang_dikirim = data.get("kode", "")
            kode_asli = config.get("kode_akses", "")
            if kode_asli and kode_yang_dikirim == kode_asli:
                self._set_headers(200)
                self.wfile.write(json.dumps({"valid": True}).encode("utf-8"))
            else:
                self._set_headers(403)
                self.wfile.write(json.dumps({"valid": False, "error": "Kode akses salah"}).encode("utf-8"))

        elif self.path == "/personalisasi":
            kode_yang_dikirim = self.headers.get("X-Access-Code", "")
            kode_asli = config.get("kode_akses", "")
            if not kode_asli or kode_yang_dikirim != kode_asli:
                self._set_headers(403)
                self.wfile.write(json.dumps({"error": "Kode akses salah. Personalisasi tidak bisa diubah."}).encode("utf-8"))
                return

            data = self._read_json_body()
            if data is None:
                self._set_headers(400)
                self.wfile.write(json.dumps({"error": "Format JSON tidak valid"}).encode("utf-8"))
                return
            for key in ["nama_ai", "nama_user", "kepribadian"]:
                if key in data and data[key] is not None:
                    config[key] = data[key]
            save_config(config)
            self._set_headers(200)
            self.wfile.write(json.dumps({"status": "tersimpan", "config": config}).encode("utf-8"))

        else:
            self._set_headers(404)
            self.wfile.write(json.dumps({"error": "not found"}).encode("utf-8"))

    def log_message(self, format, *args):
        return


def main():
    port = int(os.environ.get("PORT", config.get("port", 8000)))
    server = HTTPServer(("0.0.0.0", port), Handler)
    print("=" * 55)
    print(f"  {config.get('nama_ai', 'AI')} backend siap jalan!")
    print(f"  Model         : DeepSeek R1 (gratis, tanpa API key)")
    print(f"  Alamat server : http://127.0.0.1:{port}")
    print("  Sekarang buka file front.html di browser HP kamu")
    print("  (biarkan jendela Termux ini tetap terbuka)")
    print("  Tekan CTRL + C untuk mematikan server")
    print("=" * 55)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[INFO] Server dihentikan. Sampai jumpa!")
        server.server_close()


if __name__ == "__main__":
    main()
