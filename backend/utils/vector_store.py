"""
向量数据库工具模块
使用 ChromaDB 存储和检索工具与知识库
如果 ChromaDB 不可用，则使用内存存储作为降级方案
"""
import os
import json
import hashlib
from typing import List, Dict, Any, Optional
from utils.logger import logger

CHROMADB_AVAILABLE = False

try:
    import chromadb
    from chromadb.config import Settings
    CHROMADB_AVAILABLE = True
    logger.info("ChromaDB 已安装，将使用持久化向量存储")
except Exception as e:
    logger.warning(f"ChromaDB 不可用或初始化失败：{e}，将使用内存存储作为降级方案")


class InMemoryVectorStore:
    """内存向量存储（降级方案）"""
    
    def __init__(self):
        self.tools = {}  # id -> document + metadata
        self.knowledge = {}
        logger.debug("内存向量存储已初始化")
    
    def _generate_id(self, text: str) -> str:
        return hashlib.md5(text.encode('utf-8')).hexdigest()
    
    def add_tool(self, tool_data: Dict[str, Any]) -> str:
        vector_text = f"{tool_data['name']}: {tool_data.get('description', '')}"
        vector_id = self._generate_id(vector_text)
        
        self.tools[vector_id] = {
            'document': vector_text,
            'metadata': {
                'name': tool_data['name'],
                'function_name': tool_data.get('function_name', ''),
                'is_frequent': tool_data.get('is_frequent', False),
                'is_active': tool_data.get('is_active', True)
            }
        }
        logger.debug(f"工具已添加到内存存储：{tool_data['name']}")
        return vector_id
    
    def remove_tool(self, tool_name: str) -> bool:
        to_remove = []
        for vid, data in self.tools.items():
            if data['metadata'].get('name') == tool_name:
                to_remove.append(vid)
        
        for vid in to_remove:
            del self.tools[vid]
        
        if to_remove:
            logger.debug(f"工具已从内存存储移除：{tool_name}")
            return True
        return False
    
    def search_tools(self, query: str, n_results: int = 5) -> List[Dict[str, Any]]:
        """简单的关键词匹配搜索（降级方案）"""
        results = []
        query_lower = query.lower()
        
        for vid, data in self.tools.items():
            if not data['metadata'].get('is_active', True):
                continue
            
            doc = data['document'].lower()
            name = data['metadata'].get('name', '').lower()
            
            # 简单的关键词匹配
            if query_lower in doc or query_lower in name:
                results.append({
                    'id': vid,
                    'name': data['metadata'].get('name', ''),
                    'function_name': data['metadata'].get('function_name', ''),
                    'description': data['document'],
                    'distance': 0.0  # 模拟距离
                })
        
        # 按相关性排序（简单的长度匹配）
        results.sort(key=lambda x: len(x['description']))
        return results[:n_results]
    
    def add_knowledge(self, knowledge_data: Dict[str, Any]) -> str:
        vector_text = f"{knowledge_data['title']}: {knowledge_data['content']}"
        vector_id = self._generate_id(vector_text)
        
        self.knowledge[vector_id] = {
            'document': vector_text,
            'metadata': {
                'title': knowledge_data['title'],
                'category': knowledge_data.get('category', ''),
                'tags': json.dumps(knowledge_data.get('tags', [])),
                'is_active': knowledge_data.get('is_active', True)
            }
        }
        logger.debug(f"知识已添加到内存存储：{knowledge_data['title']}")
        return vector_id
    
    def remove_knowledge(self, knowledge_id: int) -> bool:
        to_remove = []
        for vid, data in self.knowledge.items():
            # 简单实现，实际应该通过 vector_id 查找
            if str(knowledge_id) in vid:
                to_remove.append(vid)
        
        for vid in to_remove:
            del self.knowledge[vid]
        
        if to_remove:
            logger.debug(f"知识已从内存存储移除：{knowledge_id}")
            return True
        return False
    
    def search_knowledge(self, query: str, n_results: int = 5, category: str = None) -> List[Dict[str, Any]]:
        """简单的关键词匹配搜索（降级方案）"""
        results = []
        query_lower = query.lower()
        
        for vid, data in self.knowledge.items():
            if not data['metadata'].get('is_active', True):
                continue
            
            if category and data['metadata'].get('category') != category:
                continue
            
            doc = data['document'].lower()
            title = data['metadata'].get('title', '').lower()
            
            if query_lower in doc or query_lower in title:
                results.append({
                    'id': vid,
                    'title': data['metadata'].get('title', ''),
                    'category': data['metadata'].get('category', ''),
                    'tags': json.loads(data['metadata'].get('tags', '[]')),
                    'content': data['document'],
                    'distance': 0.0
                })
        
        results.sort(key=lambda x: len(x['content']))
        return results[:n_results]
    
    def sync_all_tools(self, tools: List[Dict[str, Any]]) -> int:
        count = 0
        for tool in tools:
            if self.add_tool(tool):
                count += 1
        return count
    
    def sync_all_knowledge(self, knowledge_list: List[Dict[str, Any]]) -> int:
        count = 0
        for knowledge in knowledge_list:
            if self.add_knowledge(knowledge):
                count += 1
        return count


class VectorStore:
    """向量存储类（支持 ChromaDB 和内存存储）"""
    
    def __init__(self, persist_directory: str = None):
        self.client = None
        self.tool_collection = None
        self.knowledge_collection = None
        self.in_memory_store = InMemoryVectorStore()
        
        if not CHROMADB_AVAILABLE:
            logger.info("使用内存向量存储")
            return
        
        if persist_directory is None:
            persist_directory = os.path.join(
                os.path.dirname(os.path.dirname(__file__)),
                'instance',
                'vector_store'
            )
        
        try:
            os.makedirs(persist_directory, exist_ok=True)
            self.client = chromadb.PersistentClient(path=persist_directory)
            
            self.tool_collection = self.client.get_or_create_collection(
                name="ai_tools",
                metadata={"description": "AI 工具向量存储"}
            )
            
            self.knowledge_collection = self.client.get_or_create_collection(
                name="knowledge_base",
                metadata={"description": "知识库向量存储"}
            )
            
            logger.info("ChromaDB 向量数据库初始化成功")
        except Exception as e:
            logger.warning(f"ChromaDB 初始化失败：{e}，将使用内存存储")
            self.client = None
            self.tool_collection = None
            self.knowledge_collection = None
    
    def _generate_id(self, text: str) -> str:
        return hashlib.md5(text.encode('utf-8')).hexdigest()
    
    def add_tool(self, tool_data: Dict[str, Any]) -> str:
        if self.tool_collection:
            try:
                vector_text = f"{tool_data['name']}: {tool_data.get('description', '')}"
                vector_id = self._generate_id(vector_text)
                
                metadata = {
                    'name': tool_data['name'],
                    'function_name': tool_data.get('function_name', ''),
                    'is_frequent': str(tool_data.get('is_frequent', False)),
                    'is_active': str(tool_data.get('is_active', True))
                }
                
                self.tool_collection.upsert(
                    ids=[vector_id],
                    documents=[vector_text],
                    metadatas=[metadata]
                )
                logger.debug(f"工具已添加到 ChromaDB: {tool_data['name']}")
                return vector_id
            except Exception as e:
                logger.error(f"添加到 ChromaDB 失败：{e}，使用内存存储")
        
        return self.in_memory_store.add_tool(tool_data)
    
    def remove_tool(self, tool_name: str) -> bool:
        if self.tool_collection:
            try:
                results = self.tool_collection.query(
                    query_texts=[tool_name],
                    n_results=10,
                    where={"name": tool_name}
                )
                
                if results['ids'] and results['ids'][0]:
                    self.tool_collection.delete(ids=results['ids'][0])
                    logger.debug(f"工具已从 ChromaDB 移除：{tool_name}")
                    return True
            except Exception as e:
                logger.error(f"从 ChromaDB 移除失败：{e}")
        
        return self.in_memory_store.remove_tool(tool_name)
    
    def search_tools(self, query: str, n_results: int = 5) -> List[Dict[str, Any]]:
        if self.tool_collection:
            try:
                results = self.tool_collection.query(
                    query_texts=[query],
                    n_results=n_results,
                    where={"is_active": "True"}
                )
                
                tools = []
                if results['ids'] and results['ids'][0]:
                    for i, id in enumerate(results['ids'][0]):
                        tool = {
                            'id': id,
                            'name': results['metadatas'][0][i].get('name', ''),
                            'function_name': results['metadatas'][0][i].get('function_name', ''),
                            'description': results['documents'][0][i] if results['documents'] else '',
                            'distance': results['distances'][0][i] if results['distances'] else None
                        }
                        tools.append(tool)
                return tools
            except Exception as e:
                logger.error(f"从 ChromaDB 搜索失败：{e}，使用内存存储")
        
        return self.in_memory_store.search_tools(query, n_results)
    
    def add_knowledge(self, knowledge_data: Dict[str, Any]) -> str:
        if self.knowledge_collection:
            try:
                vector_text = f"{knowledge_data['title']}: {knowledge_data['content']}"
                vector_id = self._generate_id(vector_text)
                
                metadata = {
                    'title': knowledge_data['title'],
                    'category': knowledge_data.get('category', ''),
                    'tags': json.dumps(knowledge_data.get('tags', [])),
                    'is_active': str(knowledge_data.get('is_active', True))
                }
                
                self.knowledge_collection.upsert(
                    ids=[vector_id],
                    documents=[vector_text],
                    metadatas=[metadata]
                )
                logger.debug(f"知识已添加到 ChromaDB: {knowledge_data['title']}")
                return vector_id
            except Exception as e:
                logger.error(f"添加到 ChromaDB 失败：{e}，使用内存存储")
        
        return self.in_memory_store.add_knowledge(knowledge_data)
    
    def remove_knowledge(self, knowledge_id: int) -> bool:
        if self.knowledge_collection:
            try:
                results = self.knowledge_collection.get(
                    where={"id": str(knowledge_id)}
                )
                
                if results['ids']:
                    self.knowledge_collection.delete(ids=results['ids'])
                    logger.debug(f"知识已从 ChromaDB 移除：{knowledge_id}")
                    return True
            except Exception as e:
                logger.error(f"从 ChromaDB 移除失败：{e}")
        
        return self.in_memory_store.remove_knowledge(knowledge_id)
    
    def search_knowledge(self, query: str, n_results: int = 5, category: str = None) -> List[Dict[str, Any]]:
        if self.knowledge_collection:
            try:
                where_clause = {"is_active": "True"}
                if category:
                    where_clause["category"] = category
                
                results = self.knowledge_collection.query(
                    query_texts=[query],
                    n_results=n_results,
                    where=where_clause
                )
                
                knowledge_list = []
                if results['ids'] and results['ids'][0]:
                    for i, id in enumerate(results['ids'][0]):
                        knowledge = {
                            'id': id,
                            'title': results['metadatas'][0][i].get('title', ''),
                            'category': results['metadatas'][0][i].get('category', ''),
                            'tags': json.loads(results['metadatas'][0][i].get('tags', '[]')),
                            'content': results['documents'][0][i] if results['documents'] else '',
                            'distance': results['distances'][0][i] if results['distances'] else None
                        }
                        knowledge_list.append(knowledge)
                return knowledge_list
            except Exception as e:
                logger.error(f"从 ChromaDB 搜索失败：{e}，使用内存存储")
        
        return self.in_memory_store.search_knowledge(query, n_results, category)
    
    def sync_all_tools(self, tools: List[Dict[str, Any]]) -> int:
        count = 0
        for tool in tools:
            if self.add_tool(tool):
                count += 1
        return count
    
    def sync_all_knowledge(self, knowledge_list: List[Dict[str, Any]]) -> int:
        count = 0
        for knowledge in knowledge_list:
            if self.add_knowledge(knowledge):
                count += 1
        return count


# 全局向量存储实例
vector_store = VectorStore()


def get_vector_store() -> VectorStore:
    """获取向量存储实例"""
    return vector_store
