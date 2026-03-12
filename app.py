from flask import Flask, request, jsonify
from flask_cors import CORS
import easyocr
import cv2
import numpy as np
import re
import gspread
from oauth2client.service_account import ServiceAccountCredentials
from PIL import Image
import json
import io
import os

app = Flask(__name__)
CORS(app)

print("Loading OCR Model...")
# Inisialisasi model hanya bahasa Indonesia agar hemat RAM
reader = easyocr.Reader(['id'], gpu=False) 

def save_to_google_sheets(info_dict):
    try:
        # Ambil JSON dari Environment Variable Render
        creds_json_str = os.environ.get("GOOGLE_CREDENTIALS")
        if not creds_json_str:
            print("Kunci Google tidak ditemukan di server!")
            return False
            
        creds_dict = json.loads(creds_json_str)
        scope = ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"]
        creds = ServiceAccountCredentials.from_json_keyfile_dict(creds_dict, scope)
        client = gspread.authorize(creds)
        
        # Pastikan nama file Sheets-nya benar
        sheet = client.open("ResultOcrLive").sheet1
        all_data = sheet.get_all_records()
        no_urut = len(all_data) + 1
        
        row = [no_urut, info_dict["Nomor"], info_dict["Tanggal"], info_dict["Perihal"], info_dict["Tujuan"]]
        sheet.append_row(row)
        return True
    except Exception as e:
        print(f"Error Sheets: {e}")
        return False

def extract_info(text_list):
    info = {"Nomor": "-", "Tanggal": "-", "Perihal": "-", "Tujuan": "-"}
    full_text_raw = " ".join(text_list)
    
    no_match = re.search(r"(?i)(?:nomor|no)\s*[:.]?\s*([^\n\r]*)", full_text_raw)
    if no_match: info["Nomor"] = re.split(r"(?i)lamp", no_match.group(1))[0].strip()

    bulan_regex = r"(januari|februari|maret|april|mei|juni|juli|agustus|september|oktober|november|desember|jan|feb|mar|apr|jun|jul|agu|sep|okt|nov|des)"
    tanggal_match = re.search(fr"(?i)\b(\d{{1,2}})\s+{bulan_regex}\s+(\d{{4}})\b", full_text_raw)
    if tanggal_match: info["Tanggal"] = tanggal_match.group(0).strip()

    hal_match = re.search(r"(?i)(?:hal|perihal)\s*[:.]?\s*(.*?)(?=(?:kepada|yth|$))", full_text_raw)
    if hal_match: info["Perihal"] = hal_match.group(1).strip()

    for i, line in enumerate(text_list):
        if "kepada" in line.lower() or "yth" in line.lower():
            content = re.sub(r"(?i)kepada|yth|[:.]", "", line).strip()
            if len(content) > 3: info["Tujuan"] = content
            elif i + 1 < len(text_list): info["Tujuan"] = text_list[i+1].strip()
            break
    return info

@app.route('/scan', methods=['POST'])
def scan_document():
    if 'image' not in request.files:
        return jsonify({"error": "Tidak ada gambar"}), 400
        
    file = request.files['image']
    try:
        img_bytes = file.read()
        image = Image.open(io.BytesIO(img_bytes))
        img_array = np.array(image)
        gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)
        
        result = reader.readtext(gray, detail=0, paragraph=True)
        if not result:
            return jsonify({"error": "Teks tidak terdeteksi"}), 400
            
        info = extract_info(result)
        is_saved = save_to_google_sheets(info)
        
        if is_saved:
            return jsonify({"message": "Sukses", "data": info}), 200
        else:
            return jsonify({"error": "Gagal simpan ke Sheets"}), 500
            
    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == '__main__':
    # Pakai port dari Render, default 5000
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)