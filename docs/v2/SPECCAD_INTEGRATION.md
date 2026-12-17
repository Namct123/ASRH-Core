# SPECCAD INTEGRATION

Đối chiếu [specCAD](https://github.com/Namct123/specCAD) và mẫu drive_family/size_m.json. cad_plan chỉ nhận tube compiler_cpu. Không gọi MCP hay CadQuery. STEP, GLB và báo cáo hình học không chứng minh quán tính. [SolidCraft](https://github.com/tangency-labs/solidcraft) là tùy chọn chưa kết nối.

```mermaid
flowchart LR
 Manifest --> TubeCheck --> HOLD
 HOLD -.future.-> CAD --> Geometry --> Inertia --> Dynamics --> Ledger
```
