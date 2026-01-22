::set INPUT="I:/90_Ingest/2024_DMS_Iveco_Pretest_LCV_RNG/20241016/Data/20241016T135928"
set INPUT="\\abtvdfs2.de.bosch.com\ismdfs\ilm\abt\IMS\Platform\30_Pretest\toyotaBEV3\SyncLEDDir\extracted\sequence_id=20260121T152032"
set json=%~dp0/conf/config_toybev3Moni.json

::python check_sync.py -i %INPUT% -d --json %json%
python check_sync.py -i %INPUT% --json %json%
TIMEOUT 3


