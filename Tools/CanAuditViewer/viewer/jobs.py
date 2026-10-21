"""后台导出任务：读取连接独立创建，界面只接收结果，不跨线程共享SQLite句柄。"""
from pathlib import Path
from types import SimpleNamespace
from PyQt6.QtCore import QThread, pyqtSignal
from app.storage.secure_db import connect_database
from app.storage.trace_export import export_bundle

def export_database(source, key, target):
    """只读源库导出普通SQLite副本；拒绝覆盖，失败仅移除本次新建的目标。"""
    source, target = Path(source).resolve(), Path(target).resolve()
    if source == target:
        raise ValueError("不能覆盖原数据库")
    created = False
    db = None
    try:
        # 排他创建避免覆盖备份/原数据；SQLCipher随后向这个空文件填入明文内容。
        with target.open("xb"):
            created = True
        db = connect_database(source, key, readonly=True)
        db.execute("ATTACH DATABASE ? AS readable KEY ''", (str(target),))
        db.execute("SELECT sqlcipher_export('readable')").fetchone()
        db.execute("DETACH DATABASE readable")
    except Exception:
        if db is not None:
            db.close()
            db = None
        if created:
            target.unlink(missing_ok=True)
        raise
    finally:
        if db is not None:
            db.close()
    return target


class ExportJob(QThread):
    """支持诊断ZIP或明文数据库；调用者必须先取得用户明确确认。"""
    done = pyqtSignal(str)
    error = pyqtSignal(str)

    def __init__(self, reader, target, task_id=None, parent=None):
        """仅复制只读路径和不可变密钥上下文，仓库原连接留在GUI线程。"""
        super().__init__(parent)
        self.path, self.scope = reader.path, reader.scope
        self.target, self.task_id = target, task_id

    def run(self):
        """块级导出保留认证检查；数据库副本导出也不暴露DPAPI/SQLCipher密钥。"""
        db = None
        try:
            key = self.scope.key if self.scope else None
            if self.task_id:
                db = connect_database(self.path, key, readonly=True)
                store = SimpleNamespace(path=self.path, scope=self.scope, connection=db)
                export_bundle(store, self.task_id, self.target)
            else:
                # 旧明文库无sqlcipher_export，需要SQLite在线备份而不是文件复制WAL主库。
                if self.scope is None:
                    self._export_legacy()
                else:
                    export_database(self.path, key, self.target)
            self.done.emit(str(self.target))
        except Exception as exc:
            self.error.emit(str(exc))
        finally:
            if db is not None:
                db.close()

    def _export_legacy(self):
        """旧库同样生成独立副本，不漏掉已提交WAL；不写原库或覆盖现有文件。"""
        import sqlite3
        target, created = Path(self.target), False
        source = destination = None
        try:
            with target.open("xb"):
                created = True
            source = connect_database(self.path, readonly=True)
            destination = sqlite3.connect(str(target))
            source.backup(destination)
        except Exception:
            if destination is not None:
                destination.close()
                destination = None
            if created:
                target.unlink(missing_ok=True)
            raise
        finally:
            if source is not None:
                source.close()
            if destination is not None:
                destination.close()
