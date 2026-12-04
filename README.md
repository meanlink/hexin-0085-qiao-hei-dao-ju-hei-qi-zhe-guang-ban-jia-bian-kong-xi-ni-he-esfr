# 桥黑 · 道具黑漆遮光板夹边孔隙拟合

桂树木偶社的五名道具员用缩比黑漆板练习遮光和借展交接。夹边手记常漏某个角，馆际借用回库时也可能仅登记相近的牌号。后端以合成夹边孔隙量测拟合上分位，独立提示缺失角，封存出库时的原牌并保存回库拍照签的材料编号。演示中的照片是合成编号和人工读牌记录。

## 启动

```sh
cp .env.example .env
docker compose up -d --build --wait
docker compose exec -T backend python -m scripts.seed_demo
curl -fsS http://127.0.0.1:18514/health
curl -fsS http://127.0.0.1:18514/openapi.json
```

网关、后端和 PostgreSQL 使用 18514、19514、18014。独立 Worker 拟合，Redis 记录心跳。环境文件配端口、口令、JWT 和 seed。业务位于 backend/domain，表与校验约束见 backend/migrations。宿主配置 DATABASE_URL、REDIS_URL、JWT_SECRET、PROJECT_ID 后运行 uvicorn main:app 与 python -m core.queue_worker。重复 seed 保留借展历史。许可见 LICENSE。

并发共用档的测试以 `pytest backend/tests/test_shared_clamp.py` 运行（需指向可写的空库）。

| 角色 | 演示密码 | 工作 |
|---|---|---|
| admin | admin-hexin-demo | 验证出库资格并签回原牌 |
| operator | operator-hexin-demo | 扫量孔隙、启动拟合、登记归还照片和读牌 |
| viewer | viewer-hexin-demo | 查看分箱与借还档案 |

POST /auth/login 获取 Bearer 凭证。角色见 core/access.py 和迁移 001，角点与孔隙取值见 surveys.py 和迁移 010，模型处理结果见 forecasts.py 和迁移 020，借还状态见 returns.py 和迁移 030。

## 借展剧本

1. 09:00 查 GET /panels/PNL-BLK08，其原牌 PLATE-ORIG8，限值 0.85 mm，初轮仅有三个角记录。
2. 09:10 POST /surveys/SURVEY-OLD8/quantile，GET /jobs/{id} 见五档和缺失 SE。即使估计孔隙不大，也不可借展。
3. 09:20 向 POST /panels/PNL-BLK08/surveys 提交新 ref、setting_pct=45 和各角的 gaps。每条登记 corner、dial_pct、progress、gap_mm，四角均完成。新轮异步模型允许复核。
4. 09:30 管理员以 POST /panels/PNL-BLK08/loans 填 ref、venue、survey_ref。出库锁原牌，阻止借出期间覆盖检查。
5. 17:00 POST /loans/{ref}/photos 登记 photo_ref 与 observed_plate。误读 PLATE-WRONG 时留不符记录，不能签。重新核对 PLATE-ORIG8 后方可待签。
6. 17:10 管理员 POST /loans/{ref}/return-sign 携带正确 photo_ref。GET /loans/{ref} 与板库存显示签回、两个照片编号和空闲状态。

## 共用夹杆借单

同一根夹杆上的多块板只能共用一档。管理员先以 POST /clamp-bars/{bar}/trials 试算，按各板最新测量分别拟合，任一板缺角即停。共用档须在每块板上都有足够实测（样本数不低于 12，且该档在每块板至少两条）并且孔隙上分位不超过该板限值；在合格档中取各板余量最小值最大的档，余量相同时取刻度低者。没有合格档则整单不出库。

试算返回 basis_digest。管理员以 POST /clamp-bars/{bar}/loans 携带 ref、venue、panels 与该 digest 正式出库。出库前重新复算：若有板在试算后补测（survey 版本变化）或被借走，整单退回。并发借单争同一块板时按固定顺序锁板，落败整组不落库存。签成的借单按 ref 幂等，超时重试直接回原结果（载荷不同则 409）；GET /clamp-bar-loans/{ref} 封存共用档、各板 survey_ref、拟合样本与各档 q90。签成的板在库存中显示 clamp_bar_reservation，期间不可补测或被普通借展单借出。

## 模型

将 0–100 的模拟夹具刻度等距拆成五档，右端 100 归末档。每档至少两条数据，用档位哑变量和边沿进度拟合 0.90 的线性分位数回归，保留各档样本数和三个进度刻度中的最大估计。缺测角与目标孔隙阈值独立判定。展务交接按具名照片证据和原牌签回。
