"""
技能数据模型
技能可包含多个工具，AI 在聊天中通过技能调用工具
"""
from datetime import datetime, timezone
from app.models.base import db


class Skill(db.Model):
    """
    技能模型
    技能是一组相关工具的集合，AI 只能看到技能，通过调用技能工具来查询或执行下属工具
    """
    __tablename__ = 'skill'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False, comment='技能名称')
    slug = db.Column(db.String(50), unique=True, nullable=False, comment='技能标识，用于 AI 工具名，如 time、file')
    description = db.Column(db.Text, nullable=True, comment='技能描述')
    is_active = db.Column(db.Boolean, default=True, comment='是否启用')
    sort_order = db.Column(db.Integer, default=0, comment='排序顺序')
    created_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        comment='创建时间'
    )
    updated_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        comment='更新时间'
    )

    # 关联工具
    tools = db.relationship(
        'Tool',
        backref='skill',
        lazy='dynamic',
        foreign_keys='Tool.skill_id'
    )

    def to_dict(self):
        """转换为字典"""
        from app.models.tool import Tool
        return {
            'id': self.id,
            'name': self.name,
            'slug': self.slug,
            'description': self.description,
            'is_active': self.is_active,
            'sort_order': self.sort_order,
            'tools': [t.to_dict() for t in self.tools.filter_by(is_active=True).order_by(Tool.name).all()],
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }

    @classmethod
    def init_system_skills(cls):
        """初始化系统技能"""
        from app.models.tool import Tool

        skills_data = [
            {'name': '时间', 'slug': 'time', 'description': '时间相关能力：获取当前时间等', 'sort_order': 1},
            {'name': '文件操作', 'slug': 'file', 'description': '文件系统操作：列举目录、查看、修改、移动、创建文件等', 'sort_order': 2},
        ]

        try:
            cls.query.first()
        except Exception:
            return

        for s in skills_data:
            existing = cls.query.filter_by(name=s['name']).first()
            if not existing:
                skill = cls(**s)
                db.session.add(skill)
            else:
                existing.description = s['description']
                existing.sort_order = s.get('sort_order', existing.sort_order)
                if 'slug' in s:
                    existing.slug = s['slug']

        db.session.commit()

        # 关联工具到技能
        time_skill = cls.query.filter_by(name='时间').first()
        file_skill = cls.query.filter_by(name='文件操作').first()
        if time_skill:
            Tool.query.filter_by(name='get_current_time').update({'skill_id': time_skill.id})
        if file_skill:
            for name in ['list_directory', 'read_file', 'write_file', 'move_file', 'create_file']:
                Tool.query.filter_by(name=name).update({'skill_id': file_skill.id})
        db.session.commit()
