/* GENERATED FILE — DO NOT EDIT. Run python backend/core2/tools/generate_types.py */
/* Source: studio_core.app.create_app().openapi() */

export interface components {
  schemas: {
    "CommandResult": { "geri_sn"?: number | null; "ok": boolean; };
    "ErrorDetail": { "code": string; "message": string; };
    "ErrorResponse": { "error": components["schemas"]["ErrorDetail"]; };
    "HTTPValidationError": { "detail"?: (components["schemas"]["ValidationError"])[]; };
    "HealthResponse": { "service": string; "status": string; };
    "PowerReadinessResponse": { "queued_jobs": number; "requires_force": boolean; "running": boolean; "side_job_running": boolean; };
    "PrepareResult": { "geri_sn": number; "jeton": string; "mesgul": (string)[]; "tut_sn": number; };
    "RestartRequest": { "jeton": string; "zorla"?: boolean; };
    "SystemStatusResponse": { "comfy_available": boolean | null; "comfy_busy": boolean | null; "queued_jobs": number; "running": boolean; "training_active": boolean; "watchdog_available": boolean; };
    "ValidationError": { "ctx"?: Record<string, unknown>; "input"?: unknown; "loc": (string | number)[]; "msg": string; "type": string; };
  };
}

export interface paths {
  "/api/v1/system/commands/all/restart": {
    post: {
      operationId: "restartSystemAll";
      responses: {
        "200": components["schemas"]["CommandResult"];
        "409": components["schemas"]["ErrorResponse"];
        "503": components["schemas"]["ErrorResponse"];
      };
    };
  };
  "/api/v1/system/commands/all/shutdown": {
    post: {
      operationId: "shutdownSystemAll";
      responses: {
        "200": components["schemas"]["CommandResult"];
        "403": components["schemas"]["ErrorResponse"];
        "503": components["schemas"]["ErrorResponse"];
      };
    };
  };
  "/api/v1/system/commands/comfy/restart": {
    post: {
      operationId: "restartSystemComfy";
      responses: {
        "200": components["schemas"]["CommandResult"];
        "503": components["schemas"]["ErrorResponse"];
      };
    };
  };
  "/api/v1/system/commands/comfy/stop": {
    post: {
      operationId: "stopSystemComfy";
      responses: {
        "200": components["schemas"]["CommandResult"];
        "503": components["schemas"]["ErrorResponse"];
      };
    };
  };
  "/api/v1/system/commands/power/cancel": {
    post: {
      operationId: "cancelSystemRestart";
      responses: {
        "200": components["schemas"]["CommandResult"];
        "503": components["schemas"]["ErrorResponse"];
      };
    };
  };
  "/api/v1/system/commands/power/prepare": {
    post: {
      operationId: "prepareSystemRestart";
      responses: {
        "200": components["schemas"]["PrepareResult"];
        "503": components["schemas"]["ErrorResponse"];
      };
    };
  };
  "/api/v1/system/commands/power/restart": {
    post: {
      operationId: "requestSystemRestart";
      responses: {
        "200": components["schemas"]["CommandResult"];
        "409": components["schemas"]["ErrorResponse"];
        "422": components["schemas"]["HTTPValidationError"];
        "503": components["schemas"]["ErrorResponse"];
      };
    };
  };
  "/api/v1/system/commands/server/restart": {
    post: {
      operationId: "restartSystemServer";
      responses: {
        "200": components["schemas"]["CommandResult"];
        "409": components["schemas"]["ErrorResponse"];
        "503": components["schemas"]["ErrorResponse"];
      };
    };
  };
  "/api/v1/system/health": {
    get: {
      operationId: "getSystemHealth";
      responses: {
        "200": components["schemas"]["HealthResponse"];
      };
    };
  };
  "/api/v1/system/overview": {
    get: {
      operationId: "getSystemOverview";
      responses: {
        "200": components["schemas"]["SystemStatusResponse"];
        "503": components["schemas"]["ErrorResponse"];
      };
    };
  };
  "/api/v1/system/power/readiness": {
    get: {
      operationId: "getSystemPowerReadiness";
      responses: {
        "200": components["schemas"]["PowerReadinessResponse"];
        "503": components["schemas"]["ErrorResponse"];
      };
    };
  };
  "/api/v1/system/status": {
    get: {
      operationId: "getSystemStatus";
      responses: {
        "200": components["schemas"]["SystemStatusResponse"];
        "503": components["schemas"]["ErrorResponse"];
      };
    };
  };
}
