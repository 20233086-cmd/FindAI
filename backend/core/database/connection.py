"""
Quản lý kết nối MySQL (tùy chọn: mặc định hệ thống đọc CSV, xem FINAI_NGUON_SO).

Engine được tạo muộn (lần đầu cần) để import module này không đòi sqlalchemy/pymysql khi chỉ dùng CSV.
"""
from __future__ import annotations

import os
from typing import Iterator


class MySqlConnection:
    """Đóng gói thông số kết nối và engine; thuộc tính cấu hình được bảo vệ, chỉ lộ ra engine/session."""

    def __init__(self) -> None:
        self._user = os.getenv("MYSQL_USER", "root")
        self._password = os.getenv("MYSQL_PASSWORD", "")
        self._host = os.getenv("MYSQL_HOST", "localhost")
        self._port = int(os.getenv("MYSQL_PORT", "3306"))
        self._db = os.getenv("MYSQL_DB", "findai_db")
        self._engine = None
        self._session_factory = None

    @property
    def engine(self):
        if self._engine is None:
            from sqlalchemy import URL, create_engine
            # URL.create tự mã hóa ký tự đặc biệt (@, :, /) trong mật khẩu; ghép chuỗi f-string sẽ hỏng kết nối
            url = URL.create("mysql+pymysql", username=self._user, password=self._password, host=self._host,
                             port=self._port, database=self._db, query={"charset": "utf8mb4"})
            self._engine = create_engine(url, pool_pre_ping=True, pool_recycle=3600)
        return self._engine

    def session(self) -> Iterator:
        """Dependency cấp session truy vấn cho FastAPI (đóng sau mỗi request)."""
        from sqlalchemy.orm import sessionmaker
        if self._session_factory is None:
            self._session_factory = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)
        db = self._session_factory()
        try:
            yield db
        finally:
            db.close()


mysql = MySqlConnection()
