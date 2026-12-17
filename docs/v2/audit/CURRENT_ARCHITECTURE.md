# CURRENT ARCHITECTURE

ASRH-Core 1f4f15b · Python ≥3.11, stdlib, pypdf tùy chọn. CLI phân nhánh theo argv. KEEP agents/authenticated/agent_evaluation (provider, benchmark, review), literature và workflows/{library,fulltext,research,content_check,study,dossier,advisor,screening} (nguồn, cổng và truy vết). KEEP campaign/lab, workflows/{experiment qua local_test,science,robot,mujoco_plant}, examples và configs đã khóa. EXTEND ledger qua lớp con, cli qua v2. KEEP dashboard cũ chỉ đọc. 28 skill trong .agents/skills.
