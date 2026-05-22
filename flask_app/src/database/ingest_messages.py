"""
Conversation logging to Azure SQL (hr_chatbot database).
Currently dormant — calls are commented out in app_Flask.py.
Password is read from SQL_PASSWORD env var, never hardcoded.
"""

import os
import pyodbc


class IngestData:
    def __init__(self):
        self.server_name = "data-science-apps-prod.database.windows.net"
        self.database    = "hr_chatbot"
        self.user_id     = "datascienceteam-apps"
        self.password    = os.environ["SQL_PASSWORD"]   # Set in Azure Application Settings
        self.driver      = "ODBC Driver 18 for SQL Server"

        self.template = """
            INSERT INTO dbo.conversations_v2
                (conversation_session_id, question_id, question, response)
            VALUES (?, ?, ?, ?)
        """
        self.max_id_query = """
            WITH cte AS (SELECT max_id = MAX(conversation_session_id) FROM conversations_v2)
            SELECT max_id = CASE WHEN max_id IS NULL THEN 0 ELSE max_id END
            FROM cte
        """

    def ingest(self, data: list) -> None:
        """Insert one conversation row."""
        connection, cursor = self._connect()
        cursor.execute(self.template, data)
        connection.commit()
        connection.close()

    def get_max_id(self) -> int:
        """Return the current maximum conversation_session_id."""
        connection, cursor = self._connect()
        cursor.execute(self.max_id_query)
        row = cursor.fetchone()
        connection.close()
        return row[0]

    def _connect(self):
        conn_str = (
            f"DRIVER={self.driver};"
            f"SERVER={self.server_name};"
            f"DATABASE={self.database};"
            f"UID={self.user_id};"
            f"PWD={self.password};"
        )
        connection = pyodbc.connect(conn_str, timeout=600)
        return connection, connection.cursor()
