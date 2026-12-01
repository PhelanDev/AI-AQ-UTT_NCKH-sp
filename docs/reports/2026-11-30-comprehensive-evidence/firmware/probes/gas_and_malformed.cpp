#include "../snapshot/esp/src/main_firmware.cpp"
#include "model_data.h"
#include <cstdio>
int main() {
    audit_s8_present=true; audit_sgp41_present=true;
    init_sensors_hardware_bus(); audit_ms=31000;
    RawSensorSample s{}; hardware_read_sensor_sample(0,&s);
    bool anomaly=false;
    printf("ACQUIRED gas=%f model_max=%f normalized_clamped=%f\n",s.gas_proxy,TINYML_X_MAX[7],fminf(1,(s.gas_proxy-TINYML_FEATURE_MIN[7])/(TINYML_X_MAX[7]-TINYML_FEATURE_MIN[7])));
    for(float gas : {0.0f,100.0f,500.0f,1089.0f,2000.0f,28500.0f,50000.0f})
        printf("GAS %.0f -> predicted_pm=%f\n",gas,tinyml_predict_pm25_multisensor(120,120,166,22,95,520,gas,&anomaly));
    for(int i : {0,4,5,6}) {
        float fields[7]={120,120,166,22,95,520,110}; fields[i]=NAN;
        float pred=tinyml_predict_pm25_multisensor(fields[0],fields[1],fields[2],fields[3],fields[4],fields[5],fields[6],&anomaly);
        printf("INVALID field=%d prediction=%f anomaly=%d\n",i,pred,anomaly);
    }
    return 0;
}
