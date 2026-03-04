"""
AI 工具和知识库管理模块
"""
from typing import List, Dict, Any, Optional, Tuple
from app.tools.base import AITool, ToolRegistry
from app.models.knowledge_base import KnowledgeBase
from utils.vector_store import get_vector_store
from utils.logger import logger


class ToolManager:
    """工具管理器"""
    
    @staticmethod
    def get_frequent_tools() -> List[AITool]:
        """获取所有常用工具"""
        return AITool.query.filter_by(is_active=True, is_frequent=True).all()
    
    @staticmethod
    def get_infrequent_tools() -> List[AITool]:
        """获取所有不常用工具"""
        return AITool.query.filter_by(is_active=True, is_frequent=False).all()
    
    @staticmethod
    def search_infrequent_tools(query: str, limit: int = 5) -> List[Dict[str, Any]]:
        """
        从向量数据库搜索不常用工具
        
        Args:
            query: 搜索查询
            limit: 返回结果数量
            
        Returns:
            工具列表
        """
        vector_store = get_vector_store()
        return vector_store.search_tools(query, n_results=limit)
    
    @staticmethod
    def get_all_tools_for_context(query: str = None, limit: int = 5) -> Tuple[List[AITool], List[Dict[str, Any]]]:
        """
        获取上下文相关的工具（常用工具 + 相关的不常用工具）
        
        Args:
            query: 用户查询，用于搜索相关的不常用工具
            limit: 搜索不常用工具的数量限制
            
        Returns:
            (常用工具列表，相关的不常用工具列表)
        """
        frequent_tools = ToolManager.get_frequent_tools()
        
        # 如果有查询，搜索相关的不常用工具
        infrequent_tools = []
        if query:
            infrequent_tools = ToolManager.search_infrequent_tools(query, limit)
        
        return frequent_tools, infrequent_tools
    
    @staticmethod
    def sync_tools_to_vector_db() -> int:
        """
        同步所有不常用工具到向量数据库
        
        Returns:
            同步的工具数量
        """
        vector_store = get_vector_store()
        infrequent_tools = ToolManager.get_infrequent_tools()
        
        tools_data = []
        for tool in infrequent_tools:
            tools_data.append({
                'name': tool.name,
                'description': tool.description or '',
                'function_name': tool.function_name,
                'is_frequent': False,
                'is_active': tool.is_active
            })
        
        count = vector_store.sync_all_tools(tools_data)
        logger.info(f"同步了 {count} 个不常用工具到向量数据库")
        return count
    
    @staticmethod
    def update_tool_in_vector_db(tool: AITool) -> bool:
        """
        更新向量数据库中的工具
        
        Args:
            tool: 工具实例
            
        Returns:
            是否成功
        """
        vector_store = get_vector_store()
        
        if tool.is_frequent:
            # 常用工具从向量数据库移除
            return vector_store.remove_tool(tool.name)
        else:
            # 不常用工具添加到向量数据库
            tool_data = {
                'name': tool.name,
                'description': tool.description or '',
                'function_name': tool.function_name,
                'is_frequent': False,
                'is_active': tool.is_active
            }
            return vector_store.add_tool(tool_data) is not None


class KnowledgeManager:
    """知识库管理器"""
    
    @staticmethod
    def get_active_knowledge() -> List[KnowledgeBase]:
        """获取所有启用的知识"""
        return KnowledgeBase.query.filter_by(is_active=True).all()
    
    @staticmethod
    def search_knowledge(query: str, limit: int = 5, category: str = None) -> List[Dict[str, Any]]:
        """
        从向量数据库搜索知识
        
        Args:
            query: 搜索查询
            limit: 返回结果数量
            category: 分类过滤
            
        Returns:
            知识列表
        """
        vector_store = get_vector_store()
        return vector_store.search_knowledge(query, n_results=limit, category=category)
    
    @staticmethod
    def get_relevant_knowledge(query: str, limit: int = 5) -> List[Dict[str, Any]]:
        """
        获取与查询相关的知识
        
        Args:
            query: 用户查询
            limit: 返回结果数量
            
        Returns:
            相关知识列表
        """
        return KnowledgeManager.search_knowledge(query, limit)
    
    @staticmethod
    def sync_knowledge_to_vector_db() -> int:
        """
        同步所有知识到向量数据库
        
        Returns:
            同步的知识数量
        """
        vector_store = get_vector_store()
        knowledge_list = KnowledgeManager.get_active_knowledge()
        
        knowledge_data = []
        for knowledge in knowledge_list:
            knowledge_data.append({
                'id': knowledge.id,
                'title': knowledge.title,
                'content': knowledge.content,
                'category': knowledge.category or '',
                'tags': knowledge.tags or [],
                'is_active': True
            })
        
        count = vector_store.sync_all_knowledge(knowledge_data)
        logger.info(f"同步了 {count} 条知识到向量数据库")
        return count
    
    @staticmethod
    def update_knowledge_in_vector_db(knowledge: KnowledgeBase) -> bool:
        """
        更新向量数据库中的知识
        
        Args:
            knowledge: 知识实例
            
        Returns:
            是否成功
        """
        vector_store = get_vector_store()
        
        if not knowledge.is_active:
            # 禁用的知识从向量数据库移除
            return vector_store.remove_knowledge(knowledge.id)
        else:
            # 启用的知识添加到向量数据库
            knowledge_data = {
                'id': knowledge.id,
                'title': knowledge.title,
                'content': knowledge.content,
                'category': knowledge.category or '',
                'tags': knowledge.tags or [],
                'is_active': True
            }
            return vector_store.add_knowledge(knowledge_data) is not None
