import streamlit as st
import google.generativeai as genai
from google.oauth2.service_account import Credentials
import gspread
from PIL import Image
import json

# =====================================================================
# 1. 初期設定とセキュリティ情報（APIキーなど）の読み込み
# =====================================================================
# Streamlitの「Secrets」機能から安全にキー情報を取得します
try:
    GOOGLE_SHEET_KEY = st.secrets["GOOGLE_SHEET_KEY"]
    GEMINI_API_KEY = st.secrets["GEMINI_API_KEY"]
    GCP_SERVICE_ACCOUNT = st.secrets["gcp_service_account"]
except Exception:
    st.error("エラー: Secrets設定（APIキーやGoogle連携情報）が見つかりません。設定を確認してください。")
    st.stop()

# Googleスプレッドシートとの連携認証
try:
    scope = ["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]
    creds = Credentials.from_service_account_info(GCP_SERVICE_ACCOUNT, scopes=scope)
    client = gspread.authorize(creds)
    sheet = client.open_by_key(GOOGLE_SHEET_KEY).sheet1
except Exception as e:
    st.error(f"Googleスプレッドシートへの接続に失敗しました: {e}")
    st.stop()

# Gemini API（手書き文字認識AI）の初期化
genai.configure(api_key=GEMINI_API_KEY)

# =====================================================================
# 2. Web画面のデザインと構成
# =====================================================================
st.set_page_config(page_title="伝票データ登録システム", layout="centered")

st.title("📄 伝票画像データ自動登録システム")
st.write("伝票の写真をアップロードすると、AIが項目を自動抽出します。内容を確認・修正して登録してください。")

# セッション状態（画面の記憶保持）の初期化
if "ocr_result" not in st.session_state:
    st.session_state.ocr_result = None
if "last_uploaded_file" not in st.session_state:
    st.session_state.last_uploaded_file = None

# 画像のアップロード受付
uploaded_file = st.file_uploader("伝票の写真（JPG / PNG）を選択、またはここにドラッグ＆ドロップしてください", type=["jpg", "jpeg", "png"])

# 新しい画像がアップロードされたら、古い記憶をリセット
if uploaded_file != st.session_state.last_uploaded_file:
    st.session_state.ocr_result = None
    st.session_state.last_uploaded_file = uploaded_file

# =====================================================================
# 3. 画像が読み込まれた後の処理
# =====================================================================
if uploaded_file is not None:
    image = Image.open(uploaded_file)
    
    # 画面を左右2分割にする（左：画像表示、右：AI解析ボタン）
    col1, col2 = st.columns([1, 1])
    
    with col1:
        st.image(image, caption="アップロードされた伝票", use_container_width=True)
        
    with col2:
        st.write("### 🔍 ステップ1: AI解析")
        analyze_btn = st.button("画像から文字を読み取る", type="primary")
        
        if analyze_btn:
            with st.spinner("AIが手書き文字を解析中..."):
                try:
                    # 最新の高性能・高速モデルを使用
                    model = genai.GenerativeModel('gemini-1.5-flash')
                    
                    prompt = """
                    添付された画像は、製造・注文に関する手書きの伝票です。
                    画像内の手書き文字を注意深く読み取り、指定された各項目の値を抽出し、必ず指定のJSONフォーマットのみで出力してください。
                    
                    【抽出項目と抽出ルール】
                    1. 品名：「品名」という文字の右側（または矢印の先）にある文字列（例: ロールケーキ8ケトレー(3)、わらび餅フード、1600アンジュジュG など）
                    2. 客先：「客先」という文字の右側にある会社名や個人名（例: 廣川(株)、藤田(元第一包装) など）
                    3. 記入日：「記入日」という文字の右側にある日付（例: 6/29、6/25 など。「/」も含めて抽出してください）
                    4. 顧客担当：「顧客担当」という文字の右側にある担当者名（例: 新田、今川、宮本 など。赤文字で書かれていることが多いです）
                    5. 社内担当：「社内担当」という文字の右側にある担当者名（例: 松下、根来、日置 など。ハンコや赤枠で囲まれていることが多いです）
                    6. 厳守納期：右側にある「先行図面」や「希望納期」の枠内、またはその近くにある「厳守納期」の右側のカッコ( )内に手書きされている日付。もし何も書かれておらず空欄の場合は、文字として「空欄」と出力してください。
                    
                    【出力フォーマット】
                    必ず以下のJSONキーのみを持つオブジェクトとして返してください。余計な解説コメントや、```json などのマークダウン装飾は一切含めないでください。
                    {"品名": "...", "客先": "...", "記入日": "...", "顧客担当": "...", "社内担当": "...", "厳守納期": "..."}
                    """
                    
                    response = model.generate_content([prompt, image])
                    
                    # AIの返答からJSONをパースしてセッションに保存
                    clean_text = response.text.strip().replace("```json", "").replace("```", "")
                    st.session_state.ocr_result = json.loads(clean_text)
                    st.success("文字の読み取りが完了しました！")
                    
                except Exception as e:
                    st.error(f"AI解析中にエラーが発生しました: {e}")

    # --- ステップ2: 読み取り結果の確認と手動修正フォーム ---
    if st.session_state.ocr_result is not None:
        st.write("---")
        st.write("### 📝 ステップ2: 読み取り結果の確認・修正")
        st.info("AIの読み取りが間違っている場合は、以下の入力欄を直接書き換えて修正してください。")
        
        # AIが読み取った結果を入力欄の初期値としてセット
        res = st.session_state.ocr_result
        
        edit_pinmei = st.text_input("品名", value=res.get("品名", ""))
        edit_kyakusaki = st.text_input("客先", value=res.get("客先", ""))
        edit_kinyubi = st.text_input("記入日", value=res.get("記入日", ""))
        edit_kokyaku = st.text_input("顧客担当", value=res.get("顧客担当", ""))
        edit_shanai = st.text_input("社内担当", value=res.get("社内担当", ""))
        edit_nouki = st.text_input("厳守納期", value=res.get("厳守納期", ""))
        
        st.write("### 💾 ステップ3: スプレッドシートへの登録")
        save_btn = st.button("この内容でスプレッドシートに登録する", type="secondary")
        
        if save_btn:
            with st.spinner("スプレッドシートにデータを書き込み中..."):
                try:
                    # 画面上で修正された最新のデータを配列にまとめる
                    row_data = [
                        edit_pinmei,
                        edit_kyakusaki,
                        edit_kinyubi,
                        edit_kokyaku,
                        edit_shanai,
                        edit_nouki
                    ]
                    
                    # スプレッドシートの末尾の行に自動追加
                    sheet.append_row(row_data)
                    
                    st.success("✅ スプレッドシートへの追加が成功しました！次の写真をアップロードできます。")
                    # 登録が完了したら、現在の記憶を消去して次の画像に備える
                    st.session_state.ocr_result = None
                    
                except Exception as e:
                    st.error(f"スプレッドシートへの保存中にエラーが発生しました: {e}")
