import os
import streamlit as st
from datetime import datetime
import chromadb
from chromadb.utils import embedding_functions
from sentence_transformers import SentenceTransformer
import ollama
from pypdf import PdfReader
import hashlib

# ================== 配置 ==================
DATA_DIR = "./data"
CHROMA_DIR = "./chroma_db"
import os
DEFAULT_BGE = r"C:\Users\86180\.cache\huggingface\hub\models--BAAI--bge-small-zh-v1.5\snapshots\7999e1d3359715c523056ef9478215996d62a620"
EMBED_MODEL_PATH = os.getenv("BGE_PATH", DEFAULT_BGE)
OLLAMA_MODEL = "qwen2:1.5b"

# ================== 核心功能 ==================
@st.cache_resource
def load_embedding_model():
    """加载本地嵌入模型"""
    return SentenceTransformer(EMBED_MODEL_PATH)

@st.cache_resource
def init_chroma():
    """初始化ChromaDB"""
    client = chromadb.PersistentClient(path=CHROMA_DIR)
    embedding_func = embedding_functions.SentenceTransformerEmbeddingFunction(
        model_name=EMBED_MODEL_PATH
    )
    collection = client.get_or_create_collection(
        name="pdf_docs",
        embedding_function=embedding_func
    )
    return collection

def extract_text_from_pdf(pdf_path):
    """提取PDF文本"""
    text = ""
    with open(pdf_path, "rb") as f:
        reader = PdfReader(f)
        for page in reader.pages:
            text += page.extract_text() or ""
    return text

def chunk_text(text, chunk_size=500, overlap=50):
    """文本切块"""
    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunks.append(text[start:end])
        start += chunk_size - overlap
    return chunks

def build_vector_db():
    """构建向量数据库"""
    collection = init_chroma()
    embed_model = load_embedding_model()
    
    # 检查是否已构建
    if collection.count() > 0:
        st.info(f"✅ 已加载现有向量库，共 {collection.count()} 个文本块")
        return collection
    
    # 遍历PDF文件
    pdf_files = [f for f in os.listdir(DATA_DIR) if f.endswith(".pdf")]
    if not pdf_files:
        st.error("❌ data目录中没有PDF文件！")
        st.stop()
    
    all_chunks = []
    all_metadatas = []
    all_ids = []
    
    for pdf_file in pdf_files:
        pdf_path = os.path.join(DATA_DIR, pdf_file)
        st.info(f"📄 处理文件: {pdf_file}")
        
        # 提取文本
        text = extract_text_from_pdf(pdf_path)
        if not text.strip():
            st.warning(f"⚠️ {pdf_file} 内容为空，跳过")
            continue
        
        # 切块
        chunks = chunk_text(text)
        st.info(f"   切分为 {len(chunks)} 个文本块")
        
        # 生成ID
        for i, chunk in enumerate(chunks):
            chunk_id = hashlib.md5(f"{pdf_file}_{i}_{chunk[:50]}".encode()).hexdigest()
            all_chunks.append(chunk)
            all_metadatas.append({"source": pdf_file, "chunk_id": i})
            all_ids.append(chunk_id)
    
    # 添加到向量库
    if all_chunks:
        collection.add(
            documents=all_chunks,
            metadatas=all_metadatas,
            ids=all_ids
        )
        st.success(f"✅ 向量库构建完成！共 {len(all_chunks)} 个文本块")
    else:
        st.error("❌ 没有有效文本内容可索引！")
    
    return collection

def query_ollama(prompt, context):
    """调用Ollama生成回答"""
    system_prompt = """你是专业的本地文档阅读助手。请根据以下上下文信息回答问题。
如果上下文无法回答问题，请明确告知「根据现有文档无法回答该问题」，不要编造答案。
回答时尽量引用文档中的关键词，保持专业性和简洁性。"""
    
    full_prompt = f"""{system_prompt}

上下文信息：
---------------------
{context}
---------------------

问题：{prompt}
回答："""
    
    try:
        response = ollama.chat(
            model=OLLAMA_MODEL,
            messages=[{"role": "user", "content": full_prompt}],
            options={"temperature": 0.1}
        )
        return response["message"]["content"]
    except Exception as e:
        return f"❌ Ollama调用失败: {str(e)}"

# ================== Streamlit UI ==================
def main():
    st.set_page_config(page_title="本地智能阅读助手", layout="wide")
    st.title("📚 本地智能阅读助手")
    st.caption("Powered by ChromaDB + BGE + Qwen2 (完全本地运行)")
    
    # 初始化
    with st.spinner("🚀 初始化模型中..."):
        collection = build_vector_db()
    
    # 侧边栏信息
    with st.sidebar:
        st.subheader("📊 系统状态")
        st.write(f"向量库大小: {collection.count()} 个文本块")
        st.write(f"嵌入模型: BGE-small-zh-v1.5")
        st.write(f"LLM模型: {OLLAMA_MODEL}")
        
        if st.button("🔄 重建向量库"):
            import shutil
            shutil.rmtree(CHROMA_DIR, ignore_errors=True)
            st.experimental_rerun()
    
    # 聊天界面
    if "messages" not in st.session_state:
        st.session_state.messages = []
    
    # 显示历史
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.write(msg["content"])
    
    # 用户输入
    if prompt := st.chat_input("问我关于文档的任何问题..."):
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.write(prompt)
        
        with st.chat_message("assistant"):
            # 检索相关文档
            with st.spinner("🔍 检索相关文档..."):
                results = collection.query(
                    query_texts=[prompt],
                    n_results=3
                )
                
                # 拼接上下文
                contexts = results["documents"][0]
                sources = results["metadatas"][0]
                
                context_text = "\n\n".join([
                    f"[来源: {src['source']}] {ctx}" 
                    for ctx, src in zip(contexts, sources)
                ])
                
                # 显示检索结果
                with st.expander("🔍 检索到的相关片段"):
                    for i, (ctx, src) in enumerate(zip(contexts, sources)):
                        st.caption(f"片段 {i+1} (来源: {src['source']}):")
                        st.text(ctx[:300] + "..." if len(ctx) > 300 else ctx)
            
            # 生成回答
            with st.spinner("🤖 生成回答中..."):
                response = query_ollama(prompt, context_text)
                st.write(response)
            
            # 反馈按钮
            col1, col2 = st.columns([1, 1])
            with col1:
                if st.button("👍 有用", key=f"good_{len(st.session_state.messages)}"):
                    st.success("感谢反馈！")
            with col2:
                if st.button("👎 无用", key=f"bad_{len(st.session_state.messages)}"):
                    bad_case = {
                        "question": prompt,
                        "answer": response,
                        "context": context_text,
                        "timestamp": datetime.now().isoformat()
                    }
                    os.makedirs(DATA_DIR, exist_ok=True)
                    with open(os.path.join(DATA_DIR, "bad_cases.jsonl"), "a", encoding="utf-8") as f:
                        f.write(json.dumps(bad_case, ensure_ascii=False) + "\n")
                    st.warning("已记录为Bad Case，感谢反馈！")
            
            st.session_state.messages.append({
                "role": "assistant",
                "content": response
            })

if __name__ == "__main__":
    main()