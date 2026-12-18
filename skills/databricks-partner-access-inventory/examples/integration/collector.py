"""Synthetic example for inventory review. Never run by the inventory skill."""
import os
from databricks.sdk import AccountClient, WorkspaceClient

client = WorkspaceClient()
account = AccountClient()

def list_account_workspaces():
    """Populate the workspace picker shown when a customer connects their account."""
    return list(account.workspaces.list())

def list_job_inventory():
    """Show configured jobs in the reliability dashboard."""
    return list(client.jobs.list())

def inspect_job(job_id):
    """Show the selected job's task configuration."""
    return client.jobs.get(job_id=job_id)

def execute(sql_text, warehouse_id):
    """Submit via Statement Execution; wait_timeout=0s means poll later."""
    return client.statement_execution.execute_statement(
        warehouse_id=warehouse_id, statement=sql_text, wait_timeout='0s')

def poll(statement_id):
    return client.statement_execution.get_statement(statement_id=statement_id)

def custom_diagnostics(schema, table, warehouse_id):
    # Optional administrator-configured surface. Allowed names aren't defined here.
    return execute(f'SELECT * FROM system.{schema}.{table}', warehouse_id)
