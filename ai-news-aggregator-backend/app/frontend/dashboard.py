import streamlit as st
import requests
import pandas as pd

st.set_page_config(page_title="AI News Aggregator", layout="wide")
st.title("📰 AI News Aggregator")

API_URL = "http://127.0.0.1:8000"

tab1, tab2 = st.tabs(["Последние новости", "Истории"])

with tab1:
    st.header("Последние статьи")
    limit = st.slider("Количество", 10, 100, 30)
    
    try:
        with st.spinner("Загрузка..."):
            resp = requests.get(f"{API_URL}/articles?limit={limit}", timeout=10)
            if resp.status_code == 200:
                data = resp.json()
                if data.get("articles"):
                    df = pd.DataFrame(data["articles"])
                    st.dataframe(df[["title", "source", "published_date"]], width='stretch')
                else:
                    st.info("Пока нет статей")
            else:
                st.error(f"API ошибка: {resp.status_code}")
    except Exception as e:
        st.error(f"Не удалось подключиться к API: {e}")
        st.info("Убедись, что FastAPI запущен командой:\n`python -m app.api.main`")

with tab2:
    st.header("Истории")
    try:
        resp = requests.get(f"{API_URL}/stories?limit=10", timeout=10)
        if resp.status_code == 200:
            stories = resp.json().get("stories", [])
            for story in stories:
                with st.expander(f"📌 {story.get('title', 'Без названия')} ({story.get('size', 0)})"):
                    for art in story.get("articles", []):
                        st.markdown(f"• [{art.get('title')}]({art.get('url')})")
        else:
            st.warning("Историй пока нет")
    except:  # noqa: E722
        st.error("API недоступен")

st.caption("FastAPI + Streamlit")