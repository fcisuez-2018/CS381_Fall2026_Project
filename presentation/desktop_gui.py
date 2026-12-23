"""
Responsive Desktop GUI using Tkinter (Team 4 & Pillar 1).
Follows the Golden Rule: All I/O, database access, and remote commands
run on background worker threads, keeping the UI thread completely non-blocking.
"""

import tkinter as tk
from tkinter import ttk, messagebox
import threading
import time
from typing import Optional
from ro_ddsl.dal.database import TelemetryDatabase
from ro_ddsl.dal.audit_logger import AuditLogger
from ro_ddsl.telemetry.server import SCPPTelemetryServer


class SCPPDesktopDashboard(tk.Tk):
    """
    Tkinter Operator Dashboard for SCPP Telemetry & Siting.
    Updates dynamically via background polling threads.
    """

    def __init__(
        self,
        db: Optional[TelemetryDatabase] = None,
        telemetry_server: Optional[SCPPTelemetryServer] = None
    ):
        super().__init__()
        self.title("RO-DDSL: SCPP Simulator & Siting Dashboard (Suez & Sinai)")
        self.geometry("980x680")
        self.configure(bg="#0f172a")

        self.db = db or TelemetryDatabase()
        self.server = telemetry_server
        self.audit = AuditLogger()
        self._running = True

        self._create_widgets()
        self._start_background_workers()

    def _create_widgets(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TLabel", background="#0f172a", foreground="#f8fafc", font=("Segoe UI", 10))
        style.configure("Title.TLabel", font=("Segoe UI", 16, "bold"), foreground="#38bdf8")
        style.configure("Card.TFrame", background="#1e293b", relief="flat")
        style.configure("KpiNum.TLabel", font=("Segoe UI", 18, "bold"), foreground="#10b981", background="#1e293b")
        style.configure("KpiText.TLabel", font=("Segoe UI", 9), foreground="#94a3b8", background="#1e293b")

        # Top Title Frame
        title_frame = tk.Frame(self, bg="#0f172a", pady=10, padx=15)
        title_frame.pack(fill="x")
        ttk.Label(title_frame, text="☀️💨 RO-DDSL SCPP Simulator Operator Station", style="Title.TLabel").pack(side="left")
        self.status_lbl = tk.Label(title_frame, text="● Threading Active", bg="#064e3b", fg="#6ee7b7", padx=8, pady=3, font=("Segoe UI", 9, "bold"))
        self.status_lbl.pack(side="right")

        # KPI Metrics Row
        kpi_frame = tk.Frame(self, bg="#0f172a", padx=15, pady=5)
        kpi_frame.pack(fill="x")

        # KPI 1: Delta T
        f1 = ttk.Frame(kpi_frame, style="Card.TFrame", padding=12)
        f1.pack(side="left", fill="both", expand=True, padx=4)
        ttk.Label(f1, text="COLLECTOR ΔT", style="KpiText.TLabel").pack(anchor="w")
        self.lbl_dt = ttk.Label(f1, text="-- K", style="KpiNum.TLabel")
        self.lbl_dt.pack(anchor="w")

        # KPI 2: Wind Effect
        f2 = ttk.Frame(kpi_frame, style="Card.TFrame", padding=12)
        f2.pack(side="left", fill="both", expand=True, padx=4)
        ttk.Label(f2, text="CHIMNEY WIND FACTOR", style="KpiText.TLabel").pack(anchor="w")
        self.lbl_wind = ttk.Label(f2, text="--", style="KpiNum.TLabel")
        self.lbl_wind.pack(anchor="w")

        # KPI 3: Power Output
        f3 = ttk.Frame(kpi_frame, style="Card.TFrame", padding=12)
        f3.pack(side="left", fill="both", expand=True, padx=4)
        ttk.Label(f3, text="NET ELECTRICAL OUTPUT", style="KpiText.TLabel").pack(anchor="w")
        self.lbl_power = ttk.Label(f3, text="-- kW", style="KpiNum.TLabel")
        self.lbl_power.pack(anchor="w")

        # KPI 4: Siting Candidates
        f4 = ttk.Frame(kpi_frame, style="Card.TFrame", padding=12)
        f4.pack(side="left", fill="both", expand=True, padx=4)
        ttk.Label(f4, text="ELIGIBLE SITES (SUEZ/SINAI)", style="KpiText.TLabel").pack(anchor="w")
        self.lbl_sites = ttk.Label(f4, text="--", style="KpiNum.TLabel")
        self.lbl_sites.pack(anchor="w")

        # Remote Control Toolbar
        ctrl_frame = tk.Frame(self, bg="#1e293b", padx=15, pady=10)
        ctrl_frame.pack(fill="x", padx=15, pady=8)

        tk.Label(ctrl_frame, text="Remote Telemetry Controls:", bg="#1e293b", fg="#f8fafc", font=("Segoe UI", 10, "bold")).pack(side="left", padx=5)

        btn_brake = tk.Button(
            ctrl_frame, text="🛑 Engage Turbine Brake (Sandstorm)", bg="#ef4444", fg="white",
            font=("Segoe UI", 9, "bold"), relief="flat", padx=10, pady=5,
            command=lambda: self._dispatch_cmd_async("TURBINE_BRAKE_ENGAGE")
        )
        btn_brake.pack(side="left", padx=5)

        btn_release = tk.Button(
            ctrl_frame, text="▶️ Release Turbine Brake", bg="#10b981", fg="white",
            font=("Segoe UI", 9, "bold"), relief="flat", padx=10, pady=5,
            command=lambda: self._dispatch_cmd_async("TURBINE_BRAKE_RELEASE")
        )
        btn_release.pack(side="left", padx=5)

        btn_ingest = tk.Button(
            ctrl_frame, text="⚡ Run GEE Batch Ingestion", bg="#3b82f6", fg="white",
            font=("Segoe UI", 9, "bold"), relief="flat", padx=10, pady=5,
            command=self._run_batch_ingest_async
        )
        btn_ingest.pack(side="right", padx=5)

        # Main Table / Telemetry Feed
        middle_frame = tk.Frame(self, bg="#0f172a", padx=15, pady=5)
        middle_frame.pack(fill="both", expand=True)

        columns = ("site_id", "timestamp", "G_irrad", "T_air_c", "dt_k", "wind_eff", "power_kw", "rpm", "brake")
        self.tree = ttk.Treeview(middle_frame, columns=columns, show="headings", height=8)
        self.tree.heading("site_id", text="Site ID")
        self.tree.heading("timestamp", text="Timestamp")
        self.tree.heading("G_irrad", text="Irrad (W/m²)")
        self.tree.heading("T_air_c", text="Air Temp (°C)")
        self.tree.heading("dt_k", text="ΔT (K)")
        self.tree.heading("wind_eff", text="f_wind")
        self.tree.heading("power_kw", text="Power (kW)")
        self.tree.heading("rpm", text="RPM")
        self.tree.heading("brake", text="Brake")

        for col in columns:
            self.tree.column(col, anchor="center", width=100)

        self.tree.pack(fill="both", expand=True)

        # Audit Logs View
        log_frame = tk.Frame(self, bg="#0f172a", padx=15, pady=5)
        log_frame.pack(fill="x")
        tk.Label(log_frame, text="Audit Log Feed (Thread-Safe Lock Protected):", bg="#0f172a", fg="#94a3b8", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.log_text = tk.Text(log_frame, height=5, bg="#090d16", fg="#cbd5e1", font=("Consolas", 8), relief="flat", borderwidth=1)
        self.log_text.pack(fill="x", pady=2)

    def _start_background_workers(self):
        """Starts background daemon thread for periodic DB/telemetry querying."""
        t = threading.Thread(target=self._poll_data_worker, daemon=True, name="DesktopGuiWorkerThread")
        t.start()

    def _poll_data_worker(self):
        while self._running:
            try:
                # Thread-safe read from database
                records = self.db.get_latest_telemetry(limit=15)
                stats = self.db.get_aggregate_stats()
                logs = self.audit.get_recent_logs(limit=8)

                # Safely update UI from main thread queue using root.after
                self.after(0, self._update_ui_state, records, stats, logs)
            except Exception:
                pass
            time.sleep(1.5)

    def _update_ui_state(self, records, stats, logs):
        """Executed strictly on the UI thread via after callback."""
        if not self._running:
            return

        if records:
            latest = records[-1]
            self.lbl_dt.config(text=f"{latest.get('collector_dt_k', 0.0):.1f} K")
            self.lbl_wind.config(text=f"{latest.get('outlet_wind_eff', 0.0):.2f}")
            self.lbl_power.config(text=f"{latest.get('net_scpp_output_kw', 0.0):.1f} kW")

            # Update Treeview
            for item in self.tree.get_children():
                self.tree.delete(item)
            for r in reversed(records):
                brake_txt = "ON" if r.get("turbine_brake_state") == 1 else "OFF"
                self.tree.insert("", "end", values=(
                    r.get("site_id"),
                    str(r.get("timestamp", ""))[-8:],
                    f"{r.get('G_irrad', 0):.1f}",
                    f"{r.get('T_air_c', 0):.1f}",
                    f"{r.get('collector_dt_k', 0):.1f}",
                    f"{r.get('outlet_wind_eff', 0):.2f}",
                    f"{r.get('net_scpp_output_kw', 0):.1f}",
                    f"{r.get('turbine_rpm', 0):.0f}",
                    brake_txt
                ))

        if stats:
            self.lbl_sites.config(text=f"{stats.get('eligible_sites', 0)} / {stats.get('simulated_sites', 0)}")

        if logs:
            self.log_text.delete("1.0", tk.END)
            self.log_text.insert(tk.END, "\n".join(logs))
            self.log_text.see(tk.END)

    def _dispatch_cmd_async(self, cmd_type: str):
        """Dispatches command on a background thread so UI never freezes."""
        def _cmd_worker():
            if self.server:
                count = self.server.send_remote_command(cmd_type, target_site="ALL")
                self.after(0, lambda: messagebox.showinfo("Remote Command", f"Sent {cmd_type} to {count} sensor client(s)."))
            else:
                self.db.log_remote_command("ALL", cmd_type, "{}", "EXECUTED_LOCAL")
                self.after(0, lambda: messagebox.showinfo("Remote Command", f"Logged command {cmd_type} in database."))
        threading.Thread(target=_cmd_worker, daemon=True).start()

    def _run_batch_ingest_async(self):
        """Runs batch GEE ingestion on a background thread."""
        def _ingest_worker():
            from ro_ddsl.data.generator import generate_suez_sinai_dataset
            from ro_ddsl.dal.gee_driver import GEECSVDataSource
            from ro_ddsl.business.producer import GEEIngestionProducer
            from ro_ddsl.business.consumer import MultiprocessingSimulationConsumer
            import queue

            csv_file = generate_suez_sinai_dataset(num_samples=1000)
            ds = GEECSVDataSource(csv_file)
            q = queue.Queue(maxsize=10)
            prod = GEEIngestionProducer(ds, q, chunk_size=500)
            cons = MultiprocessingSimulationConsumer(q, db=self.db, num_workers=2)
            prod.start()
            cons.start()
            prod.join()
            cons.join()
            self.after(0, lambda: messagebox.showinfo("Ingestion Done", "1000 GEE records processed across CPU cores."))

        threading.Thread(target=_ingest_worker, daemon=True).start()

    def destroy(self):
        self._running = False
        super().destroy()


if __name__ == "__main__":
    app = SCPPDesktopDashboard()
    app.mainloop()
