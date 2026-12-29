import html
import json
import os
from pathlib import Path
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import pyautogui
import rumps
import serial
import serial.tools.list_ports

try:
    from AppKit import (
        NSApp,
        NSBackingStoreBuffered,
        NSRect,
        NSWindow,
        NSWindowStyleMaskClosable,
        NSWindowStyleMaskMiniaturizable,
        NSWindowStyleMaskResizable,
        NSWindowStyleMaskTitled,
    )
    from Foundation import NSURL
    from WebKit import WKWebView, WKWebViewConfiguration

    WEBKIT_AVAILABLE = True
except Exception:
    WEBKIT_AVAILABLE = False

APP_VERSION = "3.0.0"
GITHUB_REPO = "cw4n4ysw8h-web/protools-bridge"
UPDATE_ASSET_NAME = "ProTools_Bridge.zip"
INQUIRY_CLI_FLAG = "--inquiry-form"

# お問い合わせ送信先設定（どちらか一方を設定）
# 1. Google Apps Script (GAS) WebアプリのURLを使う場合
#    例: "https://script.google.com/macros/s/xxxxxxxx/exec"
GAS_WEBAPP_URL = "https://script.google.com/macros/s/AKfycbz_zmK0iQWY7rt7POr4dGqbK9DhRn82fpB8d0ftGuocTfQH6JmGHHfct2G-A6AA5A5z/exec"

# 2. Googleフォームに直接送信する場合（.../viewform を .../formResponse に変更）
#    例: "https://docs.google.com/forms/d/e/xxxxxxxx/formResponse"
GOOGLE_FORM_SUBMIT_URL = ""

# Googleフォームの entry ID 対応表（使う場合のみ設定）
GOOGLE_FORM_ENTRIES = {
    "category": "",   # 例: "entry.1111111111"
    "message": "",    # 例: "entry.2222222222"
    "reply_to": "",   # 例: "entry.3333333333"
    "version": "",    # 例: "entry.4444444444"
}

UPDATE_TROUBLESHOOTING_NOTE = (
    "【アプデして反応しない場合】\n"
    "1. Mac の「システム設定」＞「プライバシーとセキュリティ」を開きます。\n"
    "2. 「アクセシビリティ」または「デバイスの制御とデータへのアクセス」を選びます。\n"
    "3. 一覧に ProTools_Bridge がある場合は一度「-」で消してから「+」で"
    "選び直し、スイッチを ON にします"
)

CHANGELOG_BY_VERSION = {
    "3.0.0": (
        "・取説ガイドに「よくある質問（FAQ）」を追加\n"
        "・接続・アップデート・設定まわりの疑問と対処法をアプリ内で確認できるよう対応\n"
        "・バージョンを 3.0.0 へ更新"
    ),
    "2.9.0": (
        "・取説を WKWebView のアプリ内ウィンドウで表示するよう変更\n"
        "・取説内の全機能解説・対処法を省略なしで収録\n"
        "・ハードウェア関連の表示表記を「デバイス」に統一\n"
        "・バージョンを 2.9.0 へ更新"
    ),
    "2.8.0": (
        "・ハードウェア関連の表示表記を「デバイス」に統一\n"
        "・バージョンを 2.8.0 へ更新"
    ),
    "2.7.0": (
        "・バージョンを 2.7.0 へ更新"
    ),
    "2.6.0": (
        "・お問い合わせ入力画面を macOS ネイティブダイアログへ変更し文字入力の不具合を修正\n"
        "・お問い合わせ送信エラー時の詳細表示と応答チェックを強化\n"
        "・お問い合わせ送信先 URL を更新\n"
        "・バージョンを 2.6.0 へ更新"
    ),
    "2.5.0": (
        "・お問い合わせ送信先（GAS Webアプリ）の連携設定を反映\n"
        "・お問い合わせウィンドウ起動時のフォーカス処理を改善\n"
        "・バージョンを 2.5.0 へ更新"
    ),
    "2.4.0": (
        "・お問い合わせフォームを別プロセス化して起動時のクラッシュを修正\n"
        "・バージョンを 2.4.0 へ更新"
    ),
    "2.3.0": (
        "・メニューバーに接続中の M5 のコマンド 1〜3 を常時表示するよう変更\n"
        "・未接続時はメニューバーに「M5:未接続」と表示するよう対応\n"
        "・アプリ内「お問い合わせ」フォームから機能リクエストや連絡を送信できる機能を追加"
    ),
    "2.2.0": (
        "・バージョンを 2.2.0 へ更新\n"
        "・アップデート確認画面に反応しない場合の対処法を常設表示"
    ),
    "2.1.0": (
        "・アプリ側から各バージョンのアップデート内容を確認できる機能を追加\n"
        "・アップデート確認時に現在のバージョンの更新内容を表示するよう対応"
    ),
    "2.0.0": (
        "・アップデート確認ダイアログに更新内容を表示\n"
        "・アップデート完了／失敗時の通知表示を追加\n"
        "・キー入力の表記ゆれ自動補正（cmd→command, opt→option など）を追加"
    ),
    "1.9.0": (
        "・SSL 証明書コンテキストのフォールバック強化\n"
        "・アップデート処理のログ（update.log）記録を追加"
    ),
    "1.8.0": (
        "・certifi を同梱し、別 Mac でも SSL 検証を通せるよう対応"
    ),
}

M5_COMMANDS = ["REC", "MIX", "MARKER"]
SLOT_LABELS = {
    "REC": "1",
    "MIX": "2",
    "MARKER": "3",
}

DEFAULT_PRESET_NAMES = [
    "REC",
    "MIX",
    "SAVE",
    "PLAY_STOP",
    "LOOP_PLAY",
    "PUNCH_REC",
    "UNDO",
    "BOUNCE_MIX",
    "GROUP_ON_OFF",
    "LOAD_AUDIO",
    "EXPORT_CLIP",
    "CONSOLIDATE",
]

REMOVED_PRESETS = {"SET_MARKER", "ADD_MARKER", "METRONOME"}
DEFAULT_BINDINGS = {
    "REC": "REC",
    "MIX": "MIX",
    "MARKER": "SAVE",
}

DEFAULT_CONFIG = {
    "port_1": "",
    "port_2": "",
    "baud": 115200,
    "notify_on_connect": True,
    "preset_names": list(DEFAULT_PRESET_NAMES),
    "m5_1_bindings": dict(DEFAULT_BINDINGS),
    "m5_2_bindings": dict(DEFAULT_BINDINGS),
    "shortcuts": {
        "REC": {"type": "press", "keys": ["f12"]},
        "MIX": {"type": "hotkey", "keys": ["command", "="]},
        "SAVE": {"type": "hotkey", "keys": ["command", "s"]},
        "PLAY_STOP": {"type": "press", "keys": ["space"]},
        "LOOP_PLAY": {"type": "hotkey", "keys": ["command", "shift", "l"]},
        "PUNCH_REC": {"type": "hotkey", "keys": ["command", "shift", "p"]},
        "UNDO": {"type": "hotkey", "keys": ["command", "z"]},
        "BOUNCE_MIX": {"type": "hotkey", "keys": ["command", "option", "b"]},
        "GROUP_ON_OFF": {"type": "hotkey", "keys": ["command", "shift", "g"]},
        "LOAD_AUDIO": {"type": "hotkey", "keys": ["command", "shift", "i"]},
        "EXPORT_CLIP": {"type": "hotkey", "keys": ["command", "shift", "k"]},
        "CONSOLIDATE": {"type": "hotkey", "keys": ["command", "option", "3"]},
    },
}

LEGACY_NAME_MAP = {
    "GO_TO_TIME": "GROUP_ON_OFF",
    "GROUP_TOGGLE": "GROUP_ON_OFF",
    "QUICK_PUNCH": "PUNCH_REC",
    "EXPORT_BOUNCE": "BOUNCE_MIX",
    "IMPORT_AUDIO": "LOAD_AUDIO",
    "EXPORT_REGION": "EXPORT_CLIP",
}

KEY_ALIAS_MAP = {
    "cmd": "command",
    "command": "command",
    "opt": "option",
    "alt": "option",
    "option": "option",
    "ctrl": "control",
    "control": "control",
    "shft": "shift",
    "shift": "shift",
    "ret": "return",
    "return": "return",
    "enter": "return",
    "esc": "escape",
    "escape": "escape",
    "del": "delete",
    "delete": "delete",
    "bspc": "backspace",
    "backspace": "backspace",
    "spc": "space",
    "space": "space",
}


def get_config_path():
    app_support_dir = (
        Path.home() / "Library" / "Application Support" / "ProToolsBridge"
    )
    app_support_dir.mkdir(parents=True, exist_ok=True)
    return app_support_dir / "ProTools_Bridge_config.json"


def append_log_line(line):
    try:
        log_path = get_config_path().parent / "update.log"
        with open(log_path, "a", encoding="utf-8") as lf:
            lf.write(f"{line}\n")
    except Exception:
        pass


def _normalize_version_key(ver_str):
    return re.sub(r"^[vV]", "", str(ver_str or "").strip())


def _normalize_key_token(token):
    cleaned = str(token or "").strip().lower()
    if not cleaned:
        return ""
    return KEY_ALIAS_MAP.get(cleaned, cleaned)


def _normalize_key_list(raw_keys):
    if not isinstance(raw_keys, list):
        return []
    result = []
    for k in raw_keys:
        norm = _normalize_key_token(k)
        if norm:
            result.append(norm)
    return result


def _format_release_notes(notes_text, max_lines=10, max_chars=500):
    raw = str(notes_text or "").strip()
    if not raw:
        return "（更新内容の記載はありません）"
    lines = [line.strip() for line in raw.splitlines() if line.strip()]
    clipped = lines[:max_lines]
    joined = "\n".join(clipped)
    if len(lines) > max_lines:
        joined += "\n..."
    if len(joined) > max_chars:
        joined = joined[:max_chars].rstrip() + "..."
    return joined


def _get_changelog_for_version(ver_str, fallback_notes=""):
    cleaned = _normalize_version_key(ver_str)
    if cleaned in CHANGELOG_BY_VERSION:
        return CHANGELOG_BY_VERSION[cleaned]
    formatted = _format_release_notes(fallback_notes)
    if formatted != "（更新内容の記載はありません）":
        return formatted
    return "（このバージョンの更新内容の記載はありません）"


def _get_ssl_context():
    try:
        import certifi

        ca_file = certifi.where()
        if ca_file and os.path.exists(ca_file):
            return ssl.create_default_context(cafile=ca_file)
    except Exception:
        pass

    env_ca = os.environ.get("SSL_CERT_FILE", "").strip()
    if env_ca and os.path.exists(env_ca):
        try:
            return ssl.create_default_context(cafile=env_ca)
        except Exception:
            pass

    return ssl.create_default_context()


def _escape_applescript(text):
    return str(text).replace("\\", "\\\\").replace('"', '\\"')


def notify_user(title, subtitle="", message=""):
    body = f"{subtitle}: {message}".strip(": ") if subtitle or message else title
    script = (
        f'display notification "{_escape_applescript(body)}" '
        f'with title "{_escape_applescript(title)}"'
    )
    try:
        res = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True,
            text=True,
            timeout=3,
        )
        if res.returncode == 0:
            return
    except Exception:
        pass

    try:
        rumps.notification(title=title, subtitle=subtitle, message=message)
    except Exception as e:
        print(f"[Notify Fallback Error] {e}")


def _parse_version_tuple(ver_str):
    cleaned = _normalize_version_key(ver_str)
    parts = re.findall(r"\d+", cleaned)
    if not parts:
        return (0, 0, 0)
    return tuple(int(p) for p in parts[:4])


def _is_newer_version(latest_tag, current_version):
    return _parse_version_tuple(latest_tag) > _parse_version_tuple(
        current_version
    )


def get_current_app_bundle_path():
    exe_path = Path(sys.executable).resolve()
    for parent in [exe_path, *exe_path.parents]:
        if parent.suffix == ".app":
            return parent
    default_app = Path("/Applications/ProTools_Bridge.app")
    if default_app.exists():
        return default_app
    return None


def _post_to_gas_webapp(payload):
    clean_url = str(GAS_WEBAPP_URL or "").strip()
    if not clean_url:
        raise RuntimeError("GAS WebアプリのURL（GAS_WEBAPP_URL）が未設定です。")

    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        clean_url,
        data=body,
        headers={
            "Content-Type": "text/plain; charset=utf-8",
            "User-Agent": f"ProToolsBridge/{APP_VERSION}",
        },
        method="POST",
    )
    ctx = _get_ssl_context()
    try:
        with urllib.request.urlopen(req, timeout=15, context=ctx) as resp:
            status = getattr(resp, "status", resp.getcode())
            text = resp.read().decode("utf-8", errors="replace").strip()
            if status and not (200 <= status < 300):
                raise RuntimeError(
                    f"送信エラーが発生しました（HTTP {status}）。\n応答: {text[:300]}"
                )
            if text.startswith("{"):
                try:
                    parsed = json.loads(text)
                    if isinstance(parsed, dict) and parsed.get("ok") is False:
                        err_detail = parsed.get("error") or parsed.get("message") or "GAS側でエラーが発生しました"
                        raise RuntimeError(f"GAS側エラー: {err_detail}")
                except json.JSONDecodeError:
                    pass
            return text or "送信が完了しました。ご連絡ありがとうございます！"
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = e.read().decode("utf-8", errors="replace").strip()
        except Exception:
            pass
        raise RuntimeError(
            f"サーバー側でエラーが返されました（HTTP {e.code}: {e.reason}）。\n"
            f"URL: {clean_url}\n"
            f"詳細: {(detail or '応答本文なし')[:300]}"
        )


def _post_to_google_form(payload):
    clean_url = str(GOOGLE_FORM_SUBMIT_URL or "").strip()
    if not clean_url:
        raise RuntimeError(
            "Googleフォームの送信URL（GOOGLE_FORM_SUBMIT_URL）が未設定です。"
        )

    form_data = {}
    if GOOGLE_FORM_ENTRIES.get("category"):
        form_data[GOOGLE_FORM_ENTRIES["category"]] = payload["category"]
    if GOOGLE_FORM_ENTRIES.get("message"):
        form_data[GOOGLE_FORM_ENTRIES["message"]] = payload["message"]
    if GOOGLE_FORM_ENTRIES.get("reply_to"):
        form_data[GOOGLE_FORM_ENTRIES["reply_to"]] = payload["reply_to"] or "未記入"
    if GOOGLE_FORM_ENTRIES.get("version"):
        form_data[GOOGLE_FORM_ENTRIES["version"]] = payload["version"]

    if not form_data:
        raise RuntimeError(
            "Googleフォームの entry ID（GOOGLE_FORM_ENTRIES）が未設定です。"
        )

    encoded = urllib.parse.urlencode(form_data).encode("utf-8")
    req = urllib.request.Request(
        clean_url,
        data=encoded,
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "User-Agent": f"ProToolsBridge/{APP_VERSION}",
        },
        method="POST",
    )
    ctx = _get_ssl_context()
    with urllib.request.urlopen(req, timeout=15, context=ctx) as resp:
        if 200 <= resp.status < 400:
            return "Googleフォームへ送信しました。ご連絡ありがとうございます！"
        raise RuntimeError(f"送信エラーが発生しました（HTTP {resp.status}）。")


def submit_inquiry_payload(payload):
    try:
        if str(GAS_WEBAPP_URL or "").strip():
            msg = _post_to_gas_webapp(payload)
        elif str(GOOGLE_FORM_SUBMIT_URL or "").strip():
            msg = _post_to_google_form(payload)
        else:
            raise RuntimeError(
                "送信先URLがまだ設定されていません。\n"
                "GAS_WEBAPP_URL または GOOGLE_FORM_SUBMIT_URL を設定してください。"
            )
        append_log_line(
            f"[Inquiry Sent] category={payload.get('category')} version={payload.get('version')}"
        )
        return True, msg
    except urllib.error.URLError as e:
        err_msg = f"通信に失敗しました: {e.reason}"
        append_log_line(f"[Inquiry Error] {err_msg}")
        return False, err_msg
    except Exception as e:
        err_msg = str(e) or repr(e)
        append_log_line(f"[Inquiry Error] {err_msg}")
        return False, err_msg


def _run_osascript(script, timeout=120):
    return subprocess.run(
        ["osascript", "-e", script],
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def _show_native_alert(title, message):
    script = (
        f'display alert "{_escape_applescript(title)}" '
        f'message "{_escape_applescript(message)}" '
        f'buttons {{"OK"}} default button "OK"'
    )
    try:
        _run_osascript(script, timeout=30)
    except Exception:
        notify_user(title=title, message=message)


def open_inquiry_draft_fallback(reason=""):
    draft_path = get_config_path().parent / "inquiry_draft.txt"
    template = (
        f"ProTools_Bridge v{APP_VERSION} お問い合わせメモ\n"
        "========================================\n"
        "種類: 機能リクエスト / 開発者への連絡・質問 / 不具合・使い方の相談\n"
        "返信先（任意）: \n"
        "内容:\n\n"
    )
    if not draft_path.exists():
        draft_path.write_text(template, encoding="utf-8")
    try:
        subprocess.Popen(["open", "-a", "TextEdit", str(draft_path)])
    except Exception:
        pass
    notify_user(
        title="ProTools Bridge",
        subtitle="お問い合わせ入力画面を開けませんでした",
        message=reason or "メモファイルを開きました。",
    )


def run_inquiry_form_process():
    """macOS ネイティブダイアログでお問い合わせを入力して送信する"""
    try:
        categories = [
            "機能リクエスト（こういう機能をつけてほしい）",
            "開発者への連絡・質問",
            "不具合・使い方の相談",
        ]
        cat_list_as = ", ".join(f'"{_escape_applescript(c)}"' for c in categories)
        cat_script = (
            f'set chosenCat to choose from list {{{cat_list_as}}} '
            f'with prompt "ProTools_Bridge (v{APP_VERSION}) お問い合わせの種類を選んでください：" '
            f'default items {{"{_escape_applescript(categories[0])}"}}\n'
            f'if chosenCat is false then\n'
            f'  return "CANCELLED"\n'
            f'end if\n'
            f'return item 1 of chosenCat'
        )
        cat_res = _run_osascript(cat_script, timeout=120)
        if cat_res.returncode != 0:
            raise RuntimeError(cat_res.stderr.strip() or "種類選択ダイアログを開けませんでした。")
        category = cat_res.stdout.strip()
        if not category or category == "CANCELLED":
            return

        msg_script = (
            f'tell application "System Events"\n'
            f'  activate\n'
            f'  set dlg to display dialog "内容（欲しい機能や伝えたいこと）を入力してください：" '
            f'default answer "" with title "ProTools_Bridge お問い合わせ (v{APP_VERSION})" '
            f'buttons {{"キャンセル", "次へ"}} default button "次へ"\n'
            f'  return text returned of dlg\n'
            f'end tell'
        )
        msg_res = _run_osascript(msg_script, timeout=300)
        if msg_res.returncode != 0:
            if "User canceled" in msg_res.stderr or msg_res.returncode == 1:
                return
            raise RuntimeError(msg_res.stderr.strip() or "内容入力ダイアログを開けませんでした。")
        content = msg_res.stdout.rstrip("\r\n").strip()
        if not content:
            _show_native_alert("入力不足", "内容を入力してください。")
            return

        reply_script = (
            f'tell application "System Events"\n'
            f'  activate\n'
            f'  set dlg to display dialog "返信先（任意：メールアドレスやSNSなど）：" '
            f'default answer "" with title "ProTools_Bridge お問い合わせ (v{APP_VERSION})" '
            f'buttons {{"キャンセル", "送信する"}} default button "送信する"\n'
            f'  return text returned of dlg\n'
            f'end tell'
        )
        reply_res = _run_osascript(reply_script, timeout=300)
        if reply_res.returncode != 0:
            if "User canceled" in reply_res.stderr or reply_res.returncode == 1:
                return
            raise RuntimeError(reply_res.stderr.strip() or "返信先入力ダイアログを開けませんでした。")
        reply_to = reply_res.stdout.rstrip("\r\n").strip()

        payload = {
            "version": f"v{APP_VERSION}",
            "category": category,
            "message": content,
            "reply_to": reply_to,
        }
        ok, result_msg = submit_inquiry_payload(payload)
        if ok:
            _show_native_alert("送信完了", result_msg)
        else:
            _show_native_alert("送信エラー", result_msg)
    except Exception as e:
        append_log_line(f"[Inquiry Form Error] {e}\n{traceback.format_exc()}")
        open_inquiry_draft_fallback(str(e))


def launch_inquiry_form_detached():
    """メニューバーアプリ本体を落とさず、お問い合わせ画面を別プロセスで起動する"""
    app_bundle = get_current_app_bundle_path()
    try:
        if getattr(sys, "frozen", False) and app_bundle is not None:
            subprocess.Popen(
                ["open", "-n", str(app_bundle), "--args", INQUIRY_CLI_FLAG],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        else:
            subprocess.Popen(
                [sys.executable, os.path.abspath(__file__), INQUIRY_CLI_FLAG],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
    except Exception as e:
        append_log_line(f"[Inquiry Launch Error] {e}")
        open_inquiry_draft_fallback(str(e))


def _nl2br_escaped(text):
    return "<br>".join(html.escape(line) for line in str(text).splitlines())


def build_manual_html(version_str, history_items):
    esc_ver = html.escape(str(version_str))
    cards_html = []
    for ver, desc in history_items:
        esc_v = html.escape(str(ver))
        body_html = _nl2br_escaped(desc)
        cards_html.append(
            f'<div class="ver-card">'
            f'<div class="ver-title">[v{esc_v}]</div>'
            f'<div class="ver-body">{body_html}</div>'
            f"</div>"
        )
    history_cards_joined = "\n".join(cards_html)

    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>ProTools_Bridge (v{esc_ver}) かんたん使い方・機能・対処法ガイド</title>
<style>
  :root {{
    color-scheme: light dark;
    --bg: #f4f6f9;
    --card-bg: #ffffff;
    --text: #1c1f24;
    --muted: #596170;
    --accent: #0a66c2;
    --accent-soft: rgba(10, 102, 194, 0.11);
    --border: rgba(120, 130, 145, 0.24);
    --code-bg: rgba(120, 130, 145, 0.14);
  }}
  @media (prefers-color-scheme: dark) {{
    :root {{
      --bg: #121519;
      --card-bg: #1c2026;
      --text: #eef2f7;
      --muted: #a4aec0;
      --accent: #56a8ff;
      --accent-soft: rgba(86, 168, 255, 0.15);
      --border: rgba(255, 255, 255, 0.13);
      --code-bg: rgba(255, 255, 255, 0.11);
    }}
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    padding: 24px 28px 44px;
    font-family: -apple-system, BlinkMacSystemFont, "Hiragino Sans", "Yu Gothic", sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.68;
    font-size: 14px;
  }}
  header {{
    background: var(--card-bg);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 20px 24px;
    margin-bottom: 18px;
  }}
  .badge {{
    display: inline-block;
    background: var(--accent-soft);
    color: var(--accent);
    font-weight: 700;
    font-size: 12px;
    padding: 3px 10px;
    border-radius: 999px;
    margin-bottom: 8px;
  }}
  h1 {{
    margin: 0 0 6px;
    font-size: 20px;
  }}
  .sub {{
    margin: 0;
    color: var(--muted);
    font-size: 13px;
  }}
  section {{
    background: var(--card-bg);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 18px 24px;
    margin-bottom: 16px;
  }}
  h2 {{
    margin: 0 0 12px;
    font-size: 16px;
    border-bottom: 1px solid var(--border);
    padding-bottom: 7px;
  }}
  h3 {{
    margin: 14px 0 6px;
    font-size: 14px;
    color: var(--accent);
  }}
  ol, ul {{
    margin: 6px 0 10px;
    padding-left: 22px;
  }}
  li {{
    margin-bottom: 6px;
  }}
  p {{
    margin: 6px 0 10px;
  }}
  code {{
    background: var(--code-bg);
    padding: 2px 6px;
    border-radius: 6px;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 0.9em;
  }}
  pre {{
    background: var(--code-bg);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 10px 14px;
    overflow-x: auto;
    margin: 8px 0 10px;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 12.5px;
  }}
  .feat-list {{
    list-style: none;
    padding-left: 0;
  }}
  .feat-list > li {{
    border-bottom: 1px dashed var(--border);
    padding: 10px 0;
    margin-bottom: 0;
  }}
  .feat-list > li:last-child {{
    border-bottom: none;
    padding-bottom: 0;
  }}
  .feat-title {{
    font-weight: 700;
    display: block;
    margin-bottom: 4px;
  }}
  .ver-card {{
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 10px 14px;
    margin-top: 10px;
    background: var(--bg);
  }}
  .ver-title {{
    font-weight: 700;
    color: var(--accent);
    margin-bottom: 4px;
  }}
  .ver-body {{
    font-size: 13px;
  }}
</style>
</head>
<body>
  <header>
    <div class="badge">v{esc_ver} 取説ガイド</div>
    <h1>ProTools_Bridge (v{esc_ver}) かんたん使い方・機能・対処法ガイド</h1>
    <p class="sub">デバイスと Mac（Pro Tools）を連携するメニューバーユーティリティの全機能・設定手順・トラブルシューティング</p>
  </header>

  <section>
    <h2>【1. はじめて使うときの基本手順】</h2>
    <ol>
      <li>デバイス（M5StickC Plus 等）を USB ケーブルで Mac に接続します。<br>
      画面上のメニューバーに <code>デバイス-1: 1:REC 2:MIX 3:SAVE</code> のように接続中のデバイスとボタン 1〜3 の操作名が表示されれば接続できています。</li>
      <li>メニューの <code>デバイス-1</code> または <code>デバイス-2</code> を開き、「ボタン操作 1〜3」から押したときに動かしたい操作（録音・ミックス・保存・統合など）を選びます。</li>
      <li>Pro Tools 側の画面をクリックして選択した状態（アクティブ）にし、デバイスのボタンを押すと、選んだキー操作が自動で実行されます。</li>
    </ol>
  </section>

  <section>
    <h2>【2. 各機能の説明と使い方】</h2>
    <p>※ このアプリでいう「操作」とは、デバイスのボタンを押したときに Mac へ送るキーボードショートカット（例: <code>command + s</code> など）のことです。</p>
    <ul class="feat-list">
      <li>
        <span class="feat-title">■ メニューバーの常時表示</span>
        接続されているデバイスのボタン 1〜3 に設定されている操作名を画面上部のメニューバーに常時表示します（未接続時は <code>デバイス:未接続</code>）。
      </li>
      <li>
        <span class="feat-title">■ バージョン表示</span>
        いま動いているアプリのバージョン番号を表示します。
      </li>
      <li>
        <span class="feat-title">■ アップデートを確認</span>
        新しいバージョンが出ているか確認し、あれば更新内容を表示したうえで自動でダウンロードしてアプリを更新・再起動します。<br>
        すでに最新バージョンの場合も、現在のバージョンの更新内容を確認できます。
      </li>
      <li>
        <span class="feat-title">■ 更新履歴（バージョン別）</span>
        各バージョンのアップデート内容をいつでも開いて確認できます。
      </li>
      <li>
        <span class="feat-title">■ 使い方・対処法（取説）</span>
        このガイドをアプリ内ウィンドウで開き、いつでも見返せるようにします。
      </li>
      <li>
        <span class="feat-title">■ お問い合わせ</span>
        アプリ内の入力画面から、機能リクエストや開発者への連絡・相談を送信できます。
      </li>
      <li>
        <span class="feat-title">■ 接続状態（接続: 0/2台〜2/2台）</span>
        デバイス（最大2台）がつながっているか、どの USB ポートかを確認できます。
      </li>
      <li>
        <span class="feat-title">■ デバイス-1 / デバイス-2（ボタン操作 1〜3）</span>
        デバイス 1台目・2台目それぞれのボタン信号（1・2・3）に、どの操作を割り当てるか選ぶメニューです。
      </li>
      <li>
        <span class="feat-title">■ 新しい操作（ショートカット）を追加</span>
        デバイスのボタンを押したときに Mac へ送るショートカットを自分で新しく作る機能です。ここで作った操作は、あとから <code>デバイス-1 / デバイス-2 ＞ ボタン操作 1〜3</code> から選べるようになります。
        <ol>
          <li>操作の名前を入力して「次へ」を押す（例: <code>SPLIT_CLIP</code> / <code>FADE_IN</code> ※半角英数字と <code>_</code> がおすすめ）</li>
          <li>押させたいキーをカンマ（<code>,</code>）区切りで入力して「追加」を押す<br>
          ・キー1つの例: <code>b</code> 、 <code>space</code> 、 <code>f12</code><br>
          ・同時押しの例: <code>command,shift,b</code>（<code>cmd,shift,b</code> でも可）</li>
        </ol>
      </li>
      <li>
        <span class="feat-title">■ 操作の名前を変更</span>
        登録してある操作の名前を、わかりやすい名前に変えられます。
      </li>
      <li>
        <span class="feat-title">■ 操作のキー設定</span>
        登録してある操作が送信するキーの組み合わせを変更できます。
      </li>
      <li>
        <span class="feat-title">■ 接続時の通知: ON / OFF</span>
        デバイスがつながったり外れたりしたとき、画面の右上に通知を出すかどうかを切り替えます。
      </li>
      <li>
        <span class="feat-title">■ 設定ファイル（JSON）を再読み込み</span>
        設定ファイル（<code>ProTools_Bridge_config.json</code>）を直接書き換えたときに、アプリを再起動せず最新内容を読み込みます。
      </li>
      <li>
        <span class="feat-title">■ 初期設定にリセット</span>
        追加した操作や変更した割り当て・キー設定を、最初の状態に戻します。
      </li>
      <li>
        <span class="feat-title">■ 終了</span>
        アプリを終了します。
      </li>
    </ul>
  </section>

  <section>
    <h2>【3. バージョン別アップデート履歴】</h2>
    {history_cards_joined}
  </section>

  <section>
    <h2>【4. 動かないときの対処法】</h2>
    <h3>■ つながっているのに、ボタンを押しても Pro Tools が反応しないとき</h3>
    <p>（アップデートした直後にもよく起こります）</p>
    <ol>
      <li>Mac の「システム設定」＞「プライバシーとセキュリティ」を開きます。</li>
      <li>「アクセシビリティ」または「デバイスの制御とデータへのアクセス」を選びます。</li>
      <li>一覧に <code>ProTools_Bridge</code> がある場合は一度 <code>-</code> で消してから <code>+</code> で <code>/Applications/ProTools_Bridge.app</code> を選び直し、スイッチを ON にします（一覧にない場合は <code>+</code> から追加して ON にします）。</li>
      <li>Pro Tools の画面が最前面（選択された状態）になっているかも確認してください。</li>
    </ol>

    <h3>■ アプリが開かない・警告が出てブロックされるとき</h3>
    <ol>
      <li>ダウンロードした <code>.zip</code> を解凍し、<code>ProTools_Bridge.app</code> を「アプリケーション（<code>/Applications</code>）」フォルダに入れます。</li>
      <li>Finder で <code>ProTools_Bridge.app</code> を右クリック ＞「開く」から開いてください。</li>
    </ol>
    <p>（※ それでも開けない場合は、ターミナルで以下を実行してから開き直してください）</p>
    <pre><code>xattr -cr /Applications/ProTools_Bridge.app</code></pre>

    <h3>■ 「デバイス:未接続」のままつながらないとき</h3>
    <ol>
      <li>USB ケーブルがしっかり刺さっているか、通信できるケーブルか確認してください。</li>
      <li>デバイス側のプログラムが正しく動いて信号を送っているか確認してください。</li>
    </ol>
  </section>
  <section>
    <h2>【5. よくある質問（FAQ）】</h2>

    <h3>Q. ボタンを押しても Pro Tools が反応しません</h3>
    <p>次の順で確認してください。</p>
    <ol>
      <li>デバイスが USB ケーブルで Mac に接続されているか</li>
      <li>メニューバーのデバイス表示が「接続済み」になっているか</li>
      <li>Pro Tools が前面のウィンドウになっているか（他のアプリが前面だとキー送信先が変わります）</li>
    </ol>

    <h3>Q. 接続がよく切れます</h3>
    <p>USB ケーブルの抜き差し、別の USB ポートへの接続を試してください。アプリは自動で再接続を試みます。充電専用ケーブルでは通信できないため、データ通信対応ケーブルを使ってください。</p>

    <h3>Q. デバイスを 2 台同時に使えますか</h3>
    <p>使えます。各デバイスにボタン操作 1〜3 を割り当てでき、メニューバーの「操作の名前を変更」「操作のキー設定」でカスタマイズできます。</p>

    <h3>Q. ボタンの割り当てを変えたいです</h3>
    <p>メニューバーの「操作のキー設定」から変更できます。「新しい操作（ショートカット）を追加」で操作を増やすこともできます。</p>

    <h3>Q. アップデートの方法は？</h3>
    <p>メニューの「アップデートを確認」を押してください。新しいバージョンがあると通知され、承認すると自動で置き換えて再起動します。</p>

    <h3>Q. アップデートできません</h3>
    <p>インターネット接続を確認し、「アップデートを確認」をもう一度実行してください。直らない場合はお問い合わせください。</p>

    <h3>Q. 設定を初期状態に戻したいです</h3>
    <p>メニューの「初期設定にリセット」で戻せます。</p>

    <h3>Q. 設定ファイルはどこにありますか</h3>
    <p><code>~/Library/Application Support/ProToolsBridge/ProTools_Bridge_config.json</code> です。編集後はメニューの「設定ファイル（JSON）を再読み込み」で反映してください。</p>

    <h3>Q. 困ったときはどこに連絡すればいいですか</h3>
    <p>メニューの「お問い合わせ」から送ってください。バージョン情報が自動で付きます。</p>

    <h3>Q. 対応 OS は？</h3>
    <p>macOS です（Apple Silicon / Intel は配布ページの案内を確認してください）。</p>
  </section>
</body>
</html>
"""


def fetch_latest_release_info(repo):
    clean_repo = str(repo or "").strip()
    if not clean_repo or "YOUR_USERNAME" in clean_repo or "/" not in clean_repo:
        raise RuntimeError(
            "GITHUB_REPO が未設定です（例: 'username/protools-bridge'）。"
        )

    url = f"https://api.github.com/repos/{clean_repo}/releases/latest"
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"ProToolsBridge/{APP_VERSION}",
        },
    )
    ctx = _get_ssl_context()
    with urllib.request.urlopen(req, timeout=10, context=ctx) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    tag_name = str(data.get("tag_name", "")).strip()
    assets = data.get("assets") or []
    download_url = ""
    matched_name = ""

    for asset in assets:
        name = str(asset.get("name", ""))
        b_url = str(asset.get("browser_download_url", ""))
        if name == UPDATE_ASSET_NAME and b_url:
            download_url = b_url
            matched_name = name
            break

    if not download_url:
        for asset in assets:
            name = str(asset.get("name", ""))
            b_url = str(asset.get("browser_download_url", ""))
            if name.lower().endswith(".zip") and b_url:
                download_url = b_url
                matched_name = name
                break

    if not download_url:
        raise RuntimeError(
            "最新 Release に配布用 .zip ファイルが見つかりませんでした。"
        )

    return {
        "tag_name": tag_name,
        "download_url": download_url,
        "asset_name": matched_name,
        "notes": str(data.get("body") or "").strip(),
    }


def apply_zip_update_and_restart(download_url, target_app_path, stop_callback):
    if target_app_path is None:
        raise RuntimeError(
            "更新対象の .app パスを特定できませんでした。"
        )

    work_dir = Path(tempfile.mkdtemp(prefix="ptb_update_"))
    zip_path = work_dir / "update.zip"
    extract_dir = work_dir / "extracted"
    extract_dir.mkdir(parents=True, exist_ok=True)
    log_path = get_config_path().parent / "update.log"

    req = urllib.request.Request(
        download_url,
        headers={"User-Agent": f"ProToolsBridge/{APP_VERSION}"},
    )
    ctx = _get_ssl_context()
    with urllib.request.urlopen(req, timeout=60, context=ctx) as resp, open(
        zip_path, "wb"
    ) as out:
        shutil.copyfileobj(resp, out)

    res_unzip = subprocess.run(
        ["ditto", "-x", "-k", str(zip_path), str(extract_dir)],
        capture_output=True,
        text=True,
    )
    if res_unzip.returncode != 0:
        raise RuntimeError(f"zip の展開に失敗しました: {res_unzip.stderr}")

    found_apps = list(extract_dir.rglob("ProTools_Bridge.app"))
    if not found_apps:
        found_apps = [p for p in extract_dir.rglob("*.app")]
    if not found_apps:
        raise RuntimeError("展開した zip 内に .app が見つかりませんでした。")

    new_app_path = found_apps[0]
    subprocess.run(["xattr", "-cr", str(new_app_path)], check=False)
    subprocess.run(
        ["codesign", "--force", "--deep", "--sign", "-", str(new_app_path)],
        check=True,
    )

    staged_app = work_dir / "Staged_ProTools_Bridge.app"
    shutil.move(str(new_app_path), str(staged_app))

    dest_app = Path(target_app_path)
    backup_app = work_dir / "Backup_ProTools_Bridge.app"
    pid = os.getpid()

    script_content = f"""#!/bin/sh
LOG="{log_path}"
echo "[$(date)] Start update pid={pid} target={dest_app}" >> "$LOG"
sleep 1
while kill -0 {pid} 2>/dev/null; do
  sleep 0.2
done
if [ -d "{dest_app}" ]; then
  mv "{dest_app}" "{backup_app}" 2>/dev/null || rm -rf "{dest_app}"
fi
mv "{staged_app}" "{dest_app}"
xattr -cr "{dest_app}"
if codesign --force --deep --sign - "{dest_app}" >> "$LOG" 2>&1 && open "{dest_app}" >> "$LOG" 2>&1; then
  osascript -e 'display notification "新しいバージョンへ更新して再起動しました。" with title "ProTools Bridge"' >/dev/null 2>&1 || true
  rm -rf "{backup_app}"
  echo "[$(date)] Finished update" >> "$LOG"
else
  osascript -e 'display notification "更新または再起動に失敗しました。update.log を確認してください。" with title "ProTools Bridge"' >/dev/null 2>&1 || true
  echo "[$(date)] Failed update or launch" >> "$LOG"
fi
"""
    updater_sh = work_dir / "apply_update.sh"
    updater_sh.write_text(script_content, encoding="utf-8")
    os.chmod(updater_sh, 0o755)

    subprocess.Popen(
        ["/bin/sh", str(updater_sh)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    stop_callback()


def _deep_copy_default():
    return json.loads(json.dumps(DEFAULT_CONFIG))


def _sanitize_preset_name(raw_name):
    cleaned = re.sub(r"\s+", "_", str(raw_name).strip().upper())
    return re.sub(r"[^A-Z0-9_]", "", cleaned)


def _migrate_name(name):
    return LEGACY_NAME_MAP.get(name, name)


def _normalize_bindings(raw_bindings, preset_names, fallback_bindings=None):
    base = dict(fallback_bindings or DEFAULT_BINDINGS)
    valid_set = set(preset_names)
    if not isinstance(raw_bindings, dict):
        return base
    for m5_cmd in M5_COMMANDS:
        target = _migrate_name(
            str(raw_bindings.get(m5_cmd, base[m5_cmd])).strip().upper()
        )
        if target in {"MARKER", *REMOVED_PRESETS}:
            target = "SAVE"
        if target in valid_set:
            base[m5_cmd] = target
    return base


def load_or_create_config():
    cfg_path = get_config_path()
    if not cfg_path.exists():
        cfg = _deep_copy_default()
        try:
            with open(cfg_path, "w", encoding="utf-8") as f:
                json.dump(cfg, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"[Config] Failed to create config: {e}")
        return cfg

    try:
        with open(cfg_path, "r", encoding="utf-8") as f:
            loaded = json.load(f)
        base = _deep_copy_default()
        loaded_shortcuts = loaded.get("shortcuts", {})
        merged_shortcuts = {}
        for k, v in loaded_shortcuts.items():
            key_name = _migrate_name(_sanitize_preset_name(k))
            if not key_name or key_name in REMOVED_PRESETS:
                continue
            if isinstance(v, dict) and v.get("keys"):
                cleaned_keys = _normalize_key_list(v.get("keys", []))
                if cleaned_keys:
                    merged_shortcuts[key_name] = {
                        "type": "hotkey" if len(cleaned_keys) > 1 else "press",
                        "keys": cleaned_keys,
                    }
        for name, action in base["shortcuts"].items():
            if name not in merged_shortcuts:
                merged_shortcuts[name] = action

        preset_names = []
        for n in loaded.get("preset_names") or []:
            sn = _migrate_name(_sanitize_preset_name(n))
            if (
                sn
                and sn not in REMOVED_PRESETS
                and sn not in preset_names
                and sn in merged_shortcuts
            ):
                preset_names.append(sn)
        for name in DEFAULT_PRESET_NAMES:
            if name not in preset_names and name in merged_shortcuts:
                preset_names.append(name)
        for name in merged_shortcuts:
            if name not in preset_names:
                preset_names.append(name)

        legacy_bindings = _normalize_bindings(
            loaded.get("m5_bindings"), preset_names, DEFAULT_BINDINGS
        )
        return {
            "port_1": loaded.get("port_1", ""),
            "port_2": loaded.get("port_2", ""),
            "baud": int(loaded.get("baud", 115200)),
            "notify_on_connect": bool(loaded.get("notify_on_connect", True)),
            "preset_names": preset_names,
            "m5_1_bindings": _normalize_bindings(
                loaded.get("m5_1_bindings"), preset_names, legacy_bindings
            ),
            "m5_2_bindings": _normalize_bindings(
                loaded.get("m5_2_bindings"), preset_names, legacy_bindings
            ),
            "shortcuts": merged_shortcuts,
        }
    except Exception as e:
        print(f"[Config] Error reading config, using defaults: {e}")
        return _deep_copy_default()


def save_config(cfg_path, config_data):
    with open(cfg_path, "w", encoding="utf-8") as f:
        json.dump(config_data, f, indent=2, ensure_ascii=False)


def find_usb_ports():
    ports = []
    try:
        for p in serial.tools.list_ports.comports():
            dev = p.device
            if any(
                k in dev for k in ("usbserial", "SLAB_USBtoUART", "wchusbserial")
            ):
                ports.append(dev)
    except Exception as e:
        print(f"[Port Scan Error] {e}")
    return sorted(ports)


def execute_m5_signal(raw_line, slot_num, bindings_for_slot, shortcuts_cfg):
    label = f"デバイス-{slot_num}"
    m5_cmd = raw_line.strip().upper()
    if m5_cmd not in M5_COMMANDS:
        return
    preset_name = bindings_for_slot.get(m5_cmd, DEFAULT_BINDINGS[m5_cmd])
    action = shortcuts_cfg.get(preset_name)
    if not action or not action.get("keys"):
        return
    keys = _normalize_key_list(action["keys"])
    if not keys:
        return
    if action.get("type") == "hotkey" or len(keys) > 1:
        pyautogui.hotkey(*keys)
    else:
        pyautogui.press(keys[0])
    print(f"[{label}] {m5_cmd} -> {preset_name} ({' + '.join(keys)})")


class BridgeController:

    def __init__(self, config):
        self.config = config
        self.port_1 = config.get("port_1", "")
        self.port_2 = config.get("port_2", "")
        self.baud = int(config.get("baud", 115200))
        self.notify_on_connect = bool(config.get("notify_on_connect", True))
        self.preset_names = list(
            config.get("preset_names", _deep_copy_default()["preset_names"])
        )
        self.bindings_by_slot = {
            1: dict(
                config.get(
                    "m5_1_bindings", _deep_copy_default()["m5_1_bindings"]
                )
            ),
            2: dict(
                config.get(
                    "m5_2_bindings", _deep_copy_default()["m5_2_bindings"]
                )
            ),
        }
        self.shortcuts = config.get(
            "shortcuts", _deep_copy_default()["shortcuts"]
        )
        self.connected_ports = {}
        self.used_ports = set()
        self.pending_notifications = []
        self.lock = threading.Lock()
        self.stop_event = threading.Event()

    def apply_config_snapshot(self, cfg):
        with self.lock:
            self.config = cfg
            self.port_1 = cfg.get("port_1", "")
            self.port_2 = cfg.get("port_2", "")
            self.baud = int(cfg.get("baud", 115200))
            self.notify_on_connect = bool(cfg.get("notify_on_connect", True))
            self.preset_names = list(
                cfg.get("preset_names", _deep_copy_default()["preset_names"])
            )
            self.bindings_by_slot = {
                1: dict(
                    cfg.get(
                        "m5_1_bindings", _deep_copy_default()["m5_1_bindings"]
                    )
                ),
                2: dict(
                    cfg.get(
                        "m5_2_bindings", _deep_copy_default()["m5_2_bindings"]
                    )
                ),
            }
            self.shortcuts = cfg.get(
                "shortcuts", _deep_copy_default()["shortcuts"]
            )

    def get_connected_count(self):
        with self.lock:
            return len(self.connected_ports)

    def get_menubar_title(self):
        with self.lock:
            connected_slots = sorted(self.connected_ports.keys())
            if not connected_slots:
                return "デバイス:未接続"

            slot_texts = []
            for slot_num in connected_slots:
                bindings = self.bindings_by_slot.get(
                    slot_num, DEFAULT_BINDINGS
                )
                cmd_parts = []
                for m5_cmd in M5_COMMANDS:
                    btn_no = SLOT_LABELS[m5_cmd]
                    preset_name = bindings.get(
                        m5_cmd, DEFAULT_BINDINGS[m5_cmd]
                    )
                    cmd_parts.append(f"{btn_no}:{preset_name}")
                joined_cmds = " ".join(cmd_parts)
                if len(connected_slots) == 1:
                    slot_texts.append(f"デバイス-{slot_num}: {joined_cmds}")
                else:
                    slot_texts.append(f"デバイス-{slot_num}[{joined_cmds}]")
            return " / ".join(slot_texts)

    def get_slot_header_label(self, slot_num):
        with self.lock:
            port = self.connected_ports.get(slot_num)
        if port:
            return f"デバイス-{slot_num}（ボタン操作 1〜3） [接続中: {port.split('/')[-1]}]"
        return f"デバイス-{slot_num}（ボタン操作 1〜3） [未接続]"

    def get_status_summary(self):
        with self.lock:
            if not self.connected_ports:
                return "接続: 0/2台（デバイス待機中）"
            details = ", ".join(
                f"デバイス-{k}: {v.split('/')[-1]}"
                for k, v in sorted(self.connected_ports.items())
            )
            return f"接続: {len(self.connected_ports)}/2台 ({details})"

    def pop_notifications(self):
        with self.lock:
            items = list(self.pending_notifications)
            self.pending_notifications.clear()
            return items

    def monitor_port(self, slot_num, fixed_port):
        label = f"デバイス-{slot_num}"
        while not self.stop_event.is_set():
            target_port = fixed_port
            if not target_port:
                with self.lock:
                    available = [
                        p for p in find_usb_ports() if p not in self.used_ports
                    ]
                    if available:
                        target_port = available[0]
                        self.used_ports.add(target_port)
            if not target_port:
                time.sleep(1.5)
                continue

            was_connected = False
            try:
                with serial.Serial(target_port, self.baud, timeout=0.2) as ser:
                    time.sleep(1.0)
                    with self.lock:
                        self.connected_ports[slot_num] = target_port
                        was_connected = True
                        if self.notify_on_connect:
                            self.pending_notifications.append((
                                f"{label} が接続されました",
                                f"ポート: {target_port.split('/')[-1]}（接続中: {len(self.connected_ports)}/2台）",
                            ))
                    while not self.stop_event.is_set():
                        if ser.in_waiting > 0:
                            line = (
                                ser.readline()
                                .decode("utf-8", errors="ignore")
                                .strip()
                            )
                            if line:
                                with self.lock:
                                    slot_bindings = dict(
                                        self.bindings_by_slot.get(
                                            slot_num, DEFAULT_BINDINGS
                                        )
                                    )
                                    s_snap = json.loads(
                                        json.dumps(self.shortcuts)
                                    )
                                execute_m5_signal(
                                    line, slot_num, slot_bindings, s_snap
                                )
                        time.sleep(0.01)
            except Exception as e:
                print(f"[{label}] Error on {target_port}: {e}")
            finally:
                with self.lock:
                    had_entry = slot_num in self.connected_ports
                    self.connected_ports.pop(slot_num, None)
                    if not fixed_port:
                        self.used_ports.discard(target_port)
                    if (
                        (was_connected or had_entry)
                        and self.notify_on_connect
                        and not self.stop_event.is_set()
                    ):
                        self.pending_notifications.append((
                            f"{label} が切断されました",
                            f"ポート: {target_port.split('/')[-1]}（接続中: {len(self.connected_ports)}/2台）",
                        ))
                if not self.stop_event.is_set():
                    time.sleep(1.5)

    def start(self):
        for slot in (1, 2):
            fixed = self.port_1 if slot == 1 else self.port_2
            threading.Thread(
                target=self.monitor_port, args=(slot, fixed), daemon=True
            ).start()

    def stop(self):
        self.stop_event.set()


class ProToolsBridgeMenuBarApp(rumps.App):

    def __init__(self, controller, config_path):
        super().__init__(
            "ProToolsBridge",
            title=controller.get_menubar_title(),
            quit_button=None,
        )
        self.controller = controller
        self.config_path = config_path
        self._last_slot_labels = {1: None, 2: None}
        self._pending_update_info = None
        self._pending_latest_notes_info = None
        self._startup_checked = False
        self._startup_ticks = 0
        self._manual_window = None
        self._manual_webview = None

        self.version_item = rumps.MenuItem(
            f"バージョン: v{APP_VERSION}", callback=None
        )
        self.update_item = rumps.MenuItem(
            "アップデートを確認", callback=self.check_for_updates_manual
        )
        self.changelog_menu = rumps.MenuItem("更新履歴（バージョン別）")
        self.manual_item = rumps.MenuItem(
            "使い方・対処法（取説）", callback=self.open_manual
        )
        self.inquiry_item = rumps.MenuItem(
            "お問い合わせ", callback=self.open_inquiry_form
        )
        self.status_item = rumps.MenuItem(
            self.controller.get_status_summary(), callback=None
        )
        self.dev1_menu = rumps.MenuItem("デバイス-1（ボタン操作 1〜3） [未接続]")
        self.dev2_menu = rumps.MenuItem("デバイス-2（ボタン操作 1〜3） [未接続]")
        self.add_cmd_item = rumps.MenuItem(
            "新しい操作（ショートカット）を追加", callback=self.add_preset
        )
        self.rename_menu = rumps.MenuItem("操作の名前を変更")
        self.keys_menu = rumps.MenuItem("操作のキー設定")
        self.notify_toggle_item = rumps.MenuItem(
            self._format_notify_label(), callback=self.toggle_notify
        )
        self.reload_item = rumps.MenuItem(
            "設定ファイル（JSON）を再読み込み", callback=self.reload_config
        )
        self.reset_item = rumps.MenuItem(
            "初期設定にリセット", callback=self.reset_to_defaults
        )
        self.quit_item = rumps.MenuItem("終了", callback=self.quit_app)

        self.menu = [
            self.version_item,
            self.update_item,
            self.changelog_menu,
            self.manual_item,
            self.inquiry_item,
            None,
            self.status_item,
            None,
            self.dev1_menu,
            self.dev2_menu,
            self.add_cmd_item,
            self.rename_menu,
            self.keys_menu,
            None,
            self.notify_toggle_item,
            self.reload_item,
            self.reset_item,
            None,
            self.quit_item,
        ]

        self._refresh_menu_contents()

        self.timer = rumps.Timer(self.refresh_status, 1.0)
        self.timer.start()

    def open_inquiry_form(self, _):
        launch_inquiry_form_detached()

    def _populate_changelog_menu(self):
        self.changelog_menu.title = "更新履歴（バージョン別）"
        if self.changelog_menu._menu is not None:
            self.changelog_menu.clear()

        ordered_versions = sorted(
            CHANGELOG_BY_VERSION.keys(),
            key=_parse_version_tuple,
            reverse=True,
        )
        current_norm = _normalize_version_key(APP_VERSION)
        if current_norm not in ordered_versions:
            ordered_versions.insert(0, current_norm)

        for ver in ordered_versions:
            badge = "（現在使用中）" if ver == current_norm else ""
            self.changelog_menu.add(
                rumps.MenuItem(
                    f"v{ver}{badge} の更新内容を見る",
                    callback=lambda _, v=ver: self.show_version_changelog(v),
                )
            )

    def show_version_changelog(self, ver_str, fallback_notes=""):
        norm = _normalize_version_key(ver_str) or _normalize_version_key(
            APP_VERSION
        )
        notes = _get_changelog_for_version(norm, fallback_notes)
        rumps.alert(
            title=f"v{norm} のアップデート内容",
            message=f"【v{norm} の更新内容】\n{notes}",
            ok="OK",
        )

    def open_manual(self, _):
        history_items = [
            (ver, CHANGELOG_BY_VERSION[ver])
            for ver in sorted(
                CHANGELOG_BY_VERSION.keys(), key=_parse_version_tuple, reverse=True
            )
        ]
        manual_html = build_manual_html(APP_VERSION, history_items)
        manual_html_path = self.config_path.parent / "ProTools_Bridge_取説.html"
        manual_html_path.write_text(manual_html, encoding="utf-8")

        if not WEBKIT_AVAILABLE:
            subprocess.Popen(["open", str(manual_html_path)])
            return

        try:
            style = (
                NSWindowStyleMaskTitled
                | NSWindowStyleMaskClosable
                | NSWindowStyleMaskMiniaturizable
                | NSWindowStyleMaskResizable
            )
            rect = NSRect((0, 0), (800, 660))
            if self._manual_window is None:
                win = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
                    rect,
                    style,
                    NSBackingStoreBuffered,
                    False,
                )
                win.setTitle_(f"ProTools_Bridge (v{APP_VERSION}) - かんたん使い方・機能・対処法ガイド")
                win.setReleasedWhenClosed_(False)
                win.center()

                cfg = WKWebViewConfiguration.alloc().init()
                webview = WKWebView.alloc().initWithFrame_configuration_(
                    NSRect((0, 0), (800, 660)),
                    cfg,
                )
                webview.setAutoresizingMask_(18)
                win.contentView().addSubview_(webview)

                self._manual_window = win
                self._manual_webview = webview

            file_url = NSURL.fileURLWithPath_(str(manual_html_path))
            self._manual_webview.loadFileURL_allowingReadAccessToURL_(
                file_url,
                NSURL.fileURLWithPath_(str(manual_html_path.parent)),
            )
            self._manual_window.makeKeyAndOrderFront_(None)
            NSApp.activateIgnoringOtherApps_(True)
        except Exception as e:
            append_log_line(f"[Manual WKWebView Error] {e}\n{traceback.format_exc()}")
            subprocess.Popen(["open", str(manual_html_path)])

    def reset_to_defaults(self, _):
        choice = rumps.alert(
            title="初期設定にリセット",
            message=(
                "追加した操作や、ボタン割り当て・キー設定・通知設定をすべて"
                "初期状態に戻します。\n本当によろしいですか？"
            ),
            ok="リセットする",
            cancel="キャンセル",
        )
        if choice != 1:
            return

        fresh_cfg = _deep_copy_default()
        self.controller.apply_config_snapshot(fresh_cfg)
        self._save_and_refresh(
            "初期設定にリセットしました",
            "すべての設定を初期状態に戻しました。",
        )

    def _populate_device_menu(self, menu_item, slot_num):
        header_title = self.controller.get_slot_header_label(slot_num)
        self._last_slot_labels[slot_num] = header_title
        menu_item.title = header_title
        if menu_item._menu is not None:
            menu_item.clear()
        for m5_cmd in M5_COMMANDS:
            slot_menu = rumps.MenuItem(
                self._format_slot_menu_title(slot_num, m5_cmd)
            )
            for preset_name in self.controller.preset_names:
                slot_menu.add(
                    rumps.MenuItem(
                        self._format_choice_label(slot_num, m5_cmd, preset_name),
                        callback=lambda _, sn=slot_num, mc=m5_cmd, pn=preset_name: self.select_slot_command(
                            sn, mc, pn
                        ),
                    )
                )
            menu_item.add(slot_menu)

    def _populate_rename_menu(self, preset_names):
        self.rename_menu.title = "操作の名前を変更"
        if self.rename_menu._menu is not None:
            self.rename_menu.clear()
        for name in preset_names:
            self.rename_menu.add(
                rumps.MenuItem(
                    f"{name} の名前を変更",
                    callback=lambda _, p=name: self.rename_preset(p),
                )
            )

    def _populate_keys_menu(self, preset_names):
        self.keys_menu.title = f"操作のキー設定（全{len(preset_names)}種）"
        if self.keys_menu._menu is not None:
            self.keys_menu.clear()
        for name in preset_names:
            self.keys_menu.add(
                rumps.MenuItem(
                    self._format_key_label(name),
                    callback=lambda _, p=name: self.edit_preset_keys(p),
                )
            )

    def _refresh_menu_contents(self):
        preset_names = list(self.controller.preset_names)
        self.title = self.controller.get_menubar_title()
        self.status_item.title = self.controller.get_status_summary()
        self.notify_toggle_item.title = self._format_notify_label()
        self._populate_changelog_menu()
        self._populate_device_menu(self.dev1_menu, 1)
        self._populate_device_menu(self.dev2_menu, 2)
        self._populate_rename_menu(preset_names)
        self._populate_keys_menu(preset_names)

    def _format_notify_label(self):
        return f"接続時の通知: {'ON' if self.controller.notify_on_connect else 'OFF'}"

    def _format_slot_menu_title(self, slot_num, m5_cmd):
        cmd_no = SLOT_LABELS[m5_cmd]
        target = self.controller.bindings_by_slot.get(
            slot_num, DEFAULT_BINDINGS
        ).get(m5_cmd, DEFAULT_BINDINGS[m5_cmd])
        keys = self.controller.shortcuts.get(target, {}).get("keys", [])
        key_str = " + ".join(keys) if keys else "未設定"
        return f"ボタン操作 {cmd_no}: {target}（{key_str}）"

    def _format_choice_label(self, slot_num, m5_cmd, preset_name):
        current = self.controller.bindings_by_slot.get(
            slot_num, DEFAULT_BINDINGS
        ).get(m5_cmd, DEFAULT_BINDINGS[m5_cmd])
        keys = self.controller.shortcuts.get(preset_name, {}).get("keys", [])
        key_str = " + ".join(keys) if keys else "未設定"
        return f"{'✓ ' if current == preset_name else ''}{preset_name}（{key_str}）"

    def _format_key_label(self, preset_name):
        keys = self.controller.shortcuts.get(preset_name, {}).get("keys", [])
        return f"{preset_name}: {' + '.join(keys) if keys else '未設定'}"

    def _save_and_refresh(self, ok_title="", ok_msg=""):
        with self.controller.lock:
            snap = json.loads(json.dumps(self.controller.config))
        try:
            save_config(self.config_path, snap)
            self._refresh_menu_contents()
            if ok_title:
                notify_user(
                    title="ProTools Bridge", subtitle=ok_title, message=ok_msg
                )
        except Exception as e:
            rumps.alert("保存エラー", f"設定ファイルの保存に失敗しました: {e}")

    def _background_check_update(self, silent=False):
        try:
            info = fetch_latest_release_info(GITHUB_REPO)
            if _is_newer_version(info["tag_name"], APP_VERSION):
                with self.controller.lock:
                    self._pending_update_info = info
            elif not silent:
                notes = _get_changelog_for_version(
                    APP_VERSION, info.get("notes", "")
                )
                with self.controller.lock:
                    self._pending_latest_notes_info = {
                        "version": APP_VERSION,
                        "notes": notes,
                    }
        except Exception as e:
            if not silent:
                notify_user(
                    title="ProTools Bridge",
                    subtitle="アップデート確認に失敗しました",
                    message=str(e),
                )

    def check_for_updates_manual(self, _):
        threading.Thread(
            target=self._background_check_update, args=(False,), daemon=True
        ).start()

    def _prompt_and_install_update(self, info):
        tag = info.get("tag_name") or "最新"
        notes_preview = _get_changelog_for_version(tag, info.get("notes", ""))
        msg = (
            f"新しいバージョン（{tag}）が見つかりました（現在: v{APP_VERSION}）。\n\n"
            f"【{tag} のアップデート内容】\n{notes_preview}\n\n"
            "ダウンロードしてアプリを更新し、自動で再起動しますか？\n\n"
            f"{UPDATE_TROUBLESHOOTING_NOTE}"
        )
        choice = rumps.alert(
            title="アップデートがあります",
            message=msg,
            ok="更新して再起動",
            cancel="あとで",
        )
        if choice != 1:
            return

        notify_user(
            title="ProTools Bridge",
            subtitle="アップデートをダウンロード中...",
            message=f"{info.get('asset_name', UPDATE_ASSET_NAME)} を取得しています",
        )
        target_app = get_current_app_bundle_path()
        try:
            apply_zip_update_and_restart(
                download_url=info["download_url"],
                target_app_path=target_app,
                stop_callback=self._force_exit_for_update,
            )
        except Exception as e:
            rumps.alert(
                "アップデートエラー",
                f"更新処理中にエラーが発生しました:\n{e}",
            )

    def _force_exit_for_update(self):
        self.controller.stop()
        try:
            self.timer.stop()
        except Exception:
            pass
        rumps.quit_application()
        os._exit(0)

    def add_preset(self, _):
        name_win = rumps.Window(
            title="新しい操作を追加",
            message="操作の名前を入力してください（例: SPLIT_CLIP / FADE_IN）",
            default_text="",
            ok="次へ",
            cancel="キャンセル",
        )
        name_res = name_win.run()
        if not name_res.clicked:
            return
        new_name = _sanitize_preset_name(name_res.text)
        if not new_name:
            rumps.alert("入力エラー", "有効な操作名を入力してください。")
            return
        with self.controller.lock:
            exists = (
                new_name in self.controller.shortcuts
                or new_name in self.controller.preset_names
            )
        if exists:
            rumps.alert("重複エラー", f"「{new_name}」はすでに登録されています。")
            return

        key_win = rumps.Window(
            title=f"{new_name} のキー設定",
            message="押させたいキーをカンマ区切りで入力してください（例: b / cmd,shift,b）",
            default_text="",
            ok="追加",
            cancel="キャンセル",
        )
        key_res = key_win.run()
        if not key_res.clicked:
            return
        new_keys = _normalize_key_list(key_res.text.split(","))
        if not new_keys:
            rumps.alert("入力エラー", "キーが1つも入力されていません。")
            return

        with self.controller.lock:
            self.controller.shortcuts[new_name] = {
                "type": "hotkey" if len(new_keys) > 1 else "press",
                "keys": new_keys,
            }
            if new_name not in self.controller.preset_names:
                self.controller.preset_names.append(new_name)
            self.controller.config["preset_names"] = list(
                self.controller.preset_names
            )
            self.controller.config["shortcuts"] = self.controller.shortcuts

        self._save_and_refresh(
            "新しい操作を追加しました",
            f"{new_name}: {' + '.join(new_keys)}",
        )

    def toggle_notify(self, _):
        with self.controller.lock:
            self.controller.notify_on_connect = (
                not self.controller.notify_on_connect
            )
            self.controller.config["notify_on_connect"] = (
                self.controller.notify_on_connect
            )
        self._save_and_refresh()

    def select_slot_command(self, slot_num, m5_cmd, chosen):
        cmd_no = SLOT_LABELS[m5_cmd]
        with self.controller.lock:
            self.controller.bindings_by_slot.setdefault(
                slot_num, dict(DEFAULT_BINDINGS)
            )[m5_cmd] = chosen
            self.controller.config["m5_1_bindings"] = dict(
                self.controller.bindings_by_slot[1]
            )
            self.controller.config["m5_2_bindings"] = dict(
                self.controller.bindings_by_slot[2]
            )
        self._save_and_refresh(
            f"デバイス-{slot_num} のボタン操作 {cmd_no} を変更しました",
            f"選択: {chosen}",
        )

    def rename_preset(self, old_name):
        win = rumps.Window(
            title=f"{old_name} の名前を変更",
            message="新しい操作名を入力してください（英数字・アンダースコア推奨）",
            default_text=old_name,
            ok="変更",
            cancel="キャンセル",
        )
        res = win.run()
        if not res.clicked:
            return
        new_name = _sanitize_preset_name(res.text)
        if not new_name:
            rumps.alert("入力エラー", "有効な操作名を入力してください。")
            return
        if new_name == old_name:
            return
        with self.controller.lock:
            if new_name in self.controller.shortcuts:
                rumps.alert("重複エラー", f"「{new_name}」はすでに登録されています。")
                return
            self.controller.shortcuts[new_name] = (
                self.controller.shortcuts.pop(old_name)
            )
            self.controller.preset_names = [
                new_name if n == old_name else n
                for n in self.controller.preset_names
            ]
            for slot_num in (1, 2):
                b = self.controller.bindings_by_slot.setdefault(
                    slot_num, dict(DEFAULT_BINDINGS)
                )
                for m5_cmd, mapped in list(b.items()):
                    if mapped == old_name:
                        b[m5_cmd] = new_name
            self.controller.config["preset_names"] = list(
                self.controller.preset_names
            )
            self.controller.config["shortcuts"] = self.controller.shortcuts
            self.controller.config["m5_1_bindings"] = dict(
                self.controller.bindings_by_slot[1]
            )
            self.controller.config["m5_2_bindings"] = dict(
                self.controller.bindings_by_slot[2]
            )
        self._save_and_refresh(
            "操作名を変更しました", f"{old_name} -> {new_name}"
        )

    def edit_preset_keys(self, preset_name):
        current_keys = _normalize_key_list(
            self.controller.shortcuts.get(preset_name, {}).get("keys", [])
        )
        win = rumps.Window(
            title=f"{preset_name} のキー設定",
            message="押させたいキーをカンマ区切りで入力してください（例: f12 / cmd,shift,l）",
            default_text=",".join(current_keys),
            ok="保存",
            cancel="キャンセル",
        )
        res = win.run()
        if not res.clicked:
            return
        new_keys = _normalize_key_list(res.text.split(","))
        if not new_keys:
            rumps.alert("入力エラー", "キーが1つも入力されていません。")
            return
        with self.controller.lock:
            self.controller.shortcuts[preset_name] = {
                "type": "hotkey" if len(new_keys) > 1 else "press",
                "keys": new_keys,
            }
            self.controller.config["shortcuts"] = self.controller.shortcuts
        self._save_and_refresh(
            f"{preset_name} のキーを更新しました",
            f"キー: {' + '.join(new_keys)}",
        )

    def refresh_status(self, _):
        self._startup_ticks += 1
        if not self._startup_checked and self._startup_ticks >= 3:
            self._startup_checked = True
            threading.Thread(
                target=self._background_check_update, args=(True,), daemon=True
            ).start()

        pending_update = None
        pending_latest_notes = None
        with self.controller.lock:
            if self._pending_update_info is not None:
                pending_update = self._pending_update_info
                self._pending_update_info = None
            if self._pending_latest_notes_info is not None:
                pending_latest_notes = self._pending_latest_notes_info
                self._pending_latest_notes_info = None

        self.title = self.controller.get_menubar_title()
        self.status_item.title = self.controller.get_status_summary()
        if (
            self.controller.get_slot_header_label(1)
            != self._last_slot_labels.get(1)
            or self.controller.get_slot_header_label(2)
            != self._last_slot_labels.get(2)
        ):
            self._populate_device_menu(self.dev1_menu, 1)
            self._populate_device_menu(self.dev2_menu, 2)
        for title, msg in self.controller.pop_notifications():
            notify_user(title="ProTools Bridge", subtitle=title, message=msg)

        if pending_update is not None:
            self._prompt_and_install_update(pending_update)
        elif pending_latest_notes is not None:
            ver = pending_latest_notes["version"]
            notes = pending_latest_notes["notes"]
            rumps.alert(
                title="最新バージョンです",
                message=(
                    f"現在 v{ver} を使用中です。\n\n"
                    f"【v{ver} のアップデート内容】\n{notes}\n\n"
                    f"{UPDATE_TROUBLESHOOTING_NOTE}"
                ),
                ok="OK",
            )

    def reload_config(self, _):
        new_cfg = load_or_create_config()
        self.controller.apply_config_snapshot(new_cfg)
        self._refresh_menu_contents()
        notify_user(
            title="ProTools Bridge",
            subtitle="設定を再読み込みしました",
            message=str(self.config_path.name),
        )

    def quit_app(self, _):
        self.controller.stop()
        rumps.quit_application()


if __name__ == "__main__":
    if INQUIRY_CLI_FLAG in sys.argv[1:]:
        run_inquiry_form_process()
        sys.exit(0)

    config_path = get_config_path()
    config = load_or_create_config()
    _ = find_usb_ports()
    controller = BridgeController(config)
    controller.start()
    app = ProToolsBridgeMenuBarApp(controller, config_path)
    app.run()