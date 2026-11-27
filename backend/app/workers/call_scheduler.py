"""Clinical call scheduling is unavailable until persisted schedules are integrated."""


class CallSchedulerWorker:
    async def scan_and_dispatch_calls(self):
        # Never dispatch calls or ZNS messages to hardcoded sample patients.
        return {
            "success": False,
            "status": "UNAVAILABLE",
            "error_code": "NOT_IMPLEMENTED",
            "dispatched_count": 0,
            "detail": "Chưa tích hợp lịch gọi thực tế và tổng đài; không có cuộc gọi được gửi.",
        }


call_scheduler_worker = CallSchedulerWorker()
