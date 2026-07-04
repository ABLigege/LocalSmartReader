# evaluate.py
import pandas as pd
from llama_index.core import Settings, VectorStoreIndex, SimpleDirectoryReader, SentenceSplitter, load_index_from_storage, StorageContext
from llama_index.core.evaluation import SemanticSimilarityEvaluator
from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from llama_index.llms.ollama import Ollama
from llama_index.core.postprocessor import SentenceTransformerRerank

def evaluate_rag():
    print("🚀 开始RAG系统评估...")
    
    # 1. 加载模型
    Settings.embed_model = HuggingFaceEmbedding(model_name="BAAI/bge-small-zh-v1.5")
    Settings.llm = Ollama(model="qwen2:1.5b")
    rerank = SentenceTransformerRerank(model="BAAI/bge-reranker-base", top_n=3)

    # 2. 加载索引
    storage_context = StorageContext.from_defaults(persist_dir="./storage")
    index = load_index_from_storage(storage_context)
    
    # 3. 加载测试集
    df = pd.read_excel("./data/ground_truth.xlsx")
    
    scores = []
    print(f"共 {len(df)} 条测试数据，开始逐条评估...")
    
    for idx, row in df.iterrows():
        query = row['question']
        reference = row['reference_answer']
        
        print(f"\n[{idx+1}/{len(df)}] 问题: {query}")
        
        query_engine = index.as_query_engine(
            similarity_top_k=10,
            node_postprocessors=[rerank]
        )
        
        response = query_engine.query(query)
        response_text = str(response)
        
        # 使用语义相似度评估
        evaluator = SemanticSimilarityEvaluator(embed_model=Settings.embed_model)
        result = evaluator.evaluate(query=query, response=response_text, reference=reference)
        
        scores.append(result.score)
        print(f"得分: {result.score:.4f}")
        
    avg_score = sum(scores) / len(scores)
    print(f"\n✅ 评估完成！平均语义相似度得分: {avg_score:.4f}")

if __name__ == "__main__":
    evaluate_rag()