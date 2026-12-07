import { useState, useEffect } from 'react';
import AdminLayout from '../../../shared/components/AdminLayout';
import adminService from '../../../services/adminService';
import { useAuth } from '../../../store/AuthContext';
import toast from 'react-hot-toast';

export default function AdminUsersPage() {
  const { user: currentUser } = useAuth();
  const [users, setUsers] = useState([]);
  const [auditLogs, setAuditLogs] = useState([]);
  const [loading, setLoading] = useState(true);

  const loadData = async () => {
    setLoading(true);
    try {
      const [uRes, aRes] = await Promise.all([
        adminService.listUsers({ limit: 100 }),
        adminService.listAuditLogs({ limit: 20 }),
      ]);
      setUsers(uRes.items || []);
      setAuditLogs(aRes.items || []);
    } catch (err) {
      toast.error(err.message || 'Failed to load users from PostgreSQL');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleUpdate = async (u, patch) => {
    try {
      await adminService.updateUser(u.id, patch);
      toast.success(`Updated ${u.email}`);
      await loadData();
    } catch (err) {
      toast.error(err.message || 'Failed to update user');
    }
  };

  return (
    <AdminLayout pageTitle="Users & Access Control">
      <div className="space-y-6">
        <div className="border-b border-slate-200 pb-4 flex items-center justify-between">
          <div>
            <h1 className="font-serif text-2xl font-bold text-slate-900">
              Registered Users & PostgreSQL Session Directory
            </h1>
            <p className="text-xs text-slate-600 mt-1">
              Manage user roles, account status, active session counts, and authentication audit trails.
            </p>
          </div>
          <button
            onClick={loadData}
            className="px-3 py-1.5 bg-white border border-slate-200 hover:bg-slate-50 rounded-lg text-xs font-semibold text-slate-700 flex items-center gap-1.5"
          >
            <span className={`material-symbols-outlined text-sm ${loading ? 'animate-spin' : ''}`}>refresh</span>
            <span>Refresh</span>
          </button>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 shadow-2xs overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="bg-slate-50 border-b border-slate-200 font-mono text-[11px] uppercase text-slate-600">
                <th className="py-3 px-4">Email</th>
                <th className="py-3 px-4">Workspace / Tenant</th>
                <th className="py-3 px-4">Role</th>
                <th className="py-3 px-4">Status</th>
                <th className="py-3 px-4">Targets / Jobs</th>
                <th className="py-3 px-4">Sessions</th>
                <th className="py-3 px-4">Last Login</th>
                <th className="py-3 px-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {users.map((u) => {
                const isSelf = currentUser?.id === u.id;
                return (
                  <tr key={u.id} className="hover:bg-slate-50/70">
                    <td className="py-3 px-4 font-semibold text-slate-900">
                      {u.email}
                      {isSelf && (
                        <span className="ml-2 text-[10px] font-mono px-1.5 py-0.5 rounded bg-sky-50 text-[#0e61a1] border border-sky-200">
                          YOU
                        </span>
                      )}
                    </td>
                    <td className="py-3 px-4 text-slate-600">{u.tenant_name}</td>
                    <td className="py-3 px-4">
                      <span
                        className={`px-2 py-0.5 rounded font-mono text-[10px] font-bold border ${
                          u.role === 'ADMIN'
                            ? 'bg-purple-50 text-purple-800 border-purple-200'
                            : 'bg-slate-100 text-slate-700 border-slate-200'
                        }`}
                      >
                        {u.role}
                      </span>
                    </td>
                    <td className="py-3 px-4">
                      <span
                        className={`px-2 py-0.5 rounded font-mono text-[10px] font-bold border ${
                          u.status === 'ACTIVE'
                            ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
                            : 'bg-rose-50 text-rose-800 border-rose-200'
                        }`}
                      >
                        {u.status}
                      </span>
                    </td>
                    <td className="py-3 px-4 font-mono text-slate-700">
                      {u.targets_count} targets · {u.jobs_count} jobs
                    </td>
                    <td className="py-3 px-4 font-mono text-slate-700">{u.active_sessions_count} active</td>
                    <td className="py-3 px-4 text-slate-500 font-mono">
                      {u.last_login_at ? new Date(u.last_login_at).toLocaleString() : 'Never'}
                    </td>
                    <td className="py-3 px-4 text-right space-x-1.5">
                      {!isSelf && (
                        <>
                          <button
                            onClick={() =>
                              handleUpdate(u, { role: u.role === 'ADMIN' ? 'MEMBER' : 'ADMIN' })
                            }
                            className="px-2 py-1 rounded border border-slate-200 hover:bg-slate-100 text-[11px] font-semibold"
                          >
                            Make {u.role === 'ADMIN' ? 'Member' : 'Admin'}
                          </button>
                          <button
                            onClick={() =>
                              handleUpdate(u, {
                                status: u.status === 'ACTIVE' ? 'SUSPENDED' : 'ACTIVE',
                              })
                            }
                            className="px-2 py-1 rounded border border-slate-200 hover:bg-rose-50 text-[11px] font-semibold"
                          >
                            {u.status === 'ACTIVE' ? 'Suspend' : 'Activate'}
                          </button>
                        </>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        {/* Security Audit Log */}
        <div className="bg-white rounded-xl border border-slate-200 shadow-2xs p-4">
          <h3 className="text-xs font-bold uppercase tracking-wider text-slate-900 mb-3">
            Recent Security & Auth Audit Logs (PostgreSQL audit_logs)
          </h3>
          <div className="divide-y divide-slate-100 text-xs font-mono max-h-72 overflow-y-auto">
            {auditLogs.map((log) => (
              <div key={log.id} className="py-2 flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-800 font-bold text-[10px]">
                    {log.action}
                  </span>
                  <span className="text-slate-600">{log.resource_type}</span>
                  <span className="text-slate-400 truncate max-w-md">
                    {JSON.stringify(log.metadata_payload)}
                  </span>
                </div>
                <span className="text-slate-400 text-[11px]">
                  {new Date(log.created_at).toLocaleString()}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </AdminLayout>
  );
}
