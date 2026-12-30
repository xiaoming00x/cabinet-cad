// CabinetGen.cpp - ZW3D API plugin entry skeleton (Windows x64, VS2022)
//
// Build prerequisites:
//   - ZW3D 2025+ installed (ZW3D 2026/2027 recommended)
//   - Include: <ZW3D install dir>\api\VxApi.h
//   - Link:    <ZW3D install dir>\zw3d.lib
//   - Project / C++ / Language / Conformance mode = No (ZW3D API uses char*)
//   - DLL export name MUST be "<ProjectName>Init" / "<ProjectName>Exit" (case sensitive)
//   - Load CabinetGen.dll in ZW3D, then run command: ~插箱参数化生成
//
// Discover exact cvx/Zw STEP-import function for your ZW3D version using the
// official plugins on zdn.zwsoft.cn: "ZW3DAPITeller" (maps UI buttons to API)
// and "MCP_ZW3DAPISample" (MCP connector for AI Agent to query ZW3D APIs).
// Do NOT guess API signatures - verify with ApiDoc.zip / ApiExample.zip.

#include "VxApi.h"
#include <cstdio>
#include <cstdlib>
#include <string>

static const char* CABINET_DIR = "D:\\workspase\\2027\\gaoqian\\cabinet-cad";

static void GenerateSubrack()
{
    char cmd[2048];
    std::snprintf(cmd, sizeof(cmd),
                  "\"python\" \"%s\\generator.py\" --params \"%s\\params.json\" --out \"%s\\out\"",
                  CABINET_DIR, CABINET_DIR, CABINET_DIR);
    int rc = std::system(cmd);
    if (rc != 0) {
        ZF_CALL(cvxMsgDisp("CabinetGen: generator failed, check Python/cadquery"));
        return;
    }

    // TODO (verified API call required):
    //   Import CABINET_DIR\out\assembly.step into the active ZW3D part document.
    //   Use ZW3DAPITeller or MCP_ZW3DAPISample to obtain the exact cvx function
    //   for STEP import in your installed ZW3D version, then replace this block.
    //   e.g. cvxFileOpen / Zw... (confirm signature in VxApi.h before compiling).

    ZF_CALL(cvxMsgDisp("CabinetGen: STEP/DXF/BOM/drawing generated in out\\"));
}

extern "C" _declspec(dllexport) int CabinetGenInit(int format, void* data)
{
    (void)format;
    (void)data;
    ZF_CALL(cvxCmdFunc("插箱参数化生成", GenerateSubrack, VX_CODE_GENERAL));
    ZF_CALL(cvxMsgDisp("CabinetGen 已加载，命令: ~插箱参数化生成"));
    return 0;
}

extern "C" _declspec(dllexport) int CabinetGenExit(void)
{
    ZF_CALL(cvxCmdFuncUnload("插箱参数化生成"));
    return 0;
}
