	.file	"display_mqtt_hal.cpp"
	.text
	.literal_position
	.literal .LC11, _ZL16QCVN_BREAKPOINTS
	.literal .LC12, 1140457472
	.literal .LC13, 1135542272
	.literal .LC14, 1132068864
	.literal .LC15, 1125515264
	.literal .LC16, 1117782016
	.literal .LC17, 1112014848
	.literal .LC18, 1103626240
	.literal .LC19, 2139095039
	.align	4
	.global	tinyml_compute_vn_aqi
	.type	tinyml_compute_vn_aqi, @function
tinyml_compute_vn_aqi:
.LFB966:
	entry	sp, 48
.LCFI0:
	l32r	a8, .LC19
	wfr	f0, a2
	abs.s	f1, f0
	wfr	f2, a8
	ult.s	b0, f2, f1
	bt	b0, .L5
	movi.n	a8, 0
	wfr	f1, a8
	olt.s	b0, f0, f1
	bt	b0, .L5
	ole.s	b0, f0, f1
	movi.n	a2, 0
	bt	b0, .L1
	l32r	a8, .LC12
	movi	a2, 0x1f4
	wfr	f1, a8
	ole.s	b0, f1, f0
	bt	b0, .L1
	l32r	a8, .LC18
	wfr	f1, a8
	ole.s	b0, f0, f1
	bt	b0, .L8
	l32r	a8, .LC17
	wfr	f1, a8
	ole.s	b0, f0, f1
	bt	b0, .L9
	l32r	a8, .LC16
	wfr	f1, a8
	ole.s	b0, f0, f1
	bt	b0, .L10
	l32r	a8, .LC15
	wfr	f1, a8
	ole.s	b0, f0, f1
	bt	b0, .L11
	l32r	a8, .LC14
	wfr	f1, a8
	ole.s	b0, f0, f1
	bt	b0, .L12
	l32r	a8, .LC13
	wfr	f1, a8
	ole.s	b0, f0, f1
	bt	b0, .L13
	l32r	a9, .LC12
	movi.n	a8, 6
	wfr	f1, a9
	j	.L3
.L8:
	movi.n	a8, 0
	j	.L3
.L9:
	movi.n	a8, 1
	j	.L3
.L10:
	movi.n	a8, 2
	j	.L3
.L11:
	movi.n	a8, 3
	j	.L3
.L12:
	movi.n	a8, 4
	j	.L3
.L13:
	movi.n	a8, 5
.L3:
	l32r	a9, .LC11
	slli	a8, a8, 4
	add.n	a8, a9, a8
	lsi	f2, a8, 0
	ssi	f0, sp, 12
	sub.s	f0, f1, f2
	lsi	f3, a8, 12
	rfr	a11, f0
	lsi	f1, a8, 8
	sub.s	f0, f3, f1
	ssi	f2, sp, 8
	rfr	a10, f0
	ssi	f1, sp, 4
	call8	__divsf3
	lsi	f2, sp, 8
	lsi	f0, sp, 12
	sub.s	f0, f0, f2
	wfr	f2, a10
	lsi	f1, sp, 4
	madd.s	f1, f2, f0
	s32i.n	a10, sp, 0
	rfr	a10, f1
	call8	roundf
	wfr	f0, a10
	trunc.s	a2, f0, 0
	movi	a8, 0x1f4
	min	a2, a2, a8
	movi.n	a8, 0
	s32i.n	a10, sp, 0
	max	a2, a2, a8
	j	.L1
.L5:
	movi.n	a2, -1
.L1:
	memw
	retw.n
.LFE966:
	.size	tinyml_compute_vn_aqi, .-tinyml_compute_vn_aqi
	.section	.rodata.str1.4,"aMS",@progbits,1
	.align	4
.LC20:
	.string	"Unavailable"
	.align	4
.LC22:
	.string	"Good"
	.align	4
.LC24:
	.string	"Moderate"
	.align	4
.LC26:
	.string	"Unhealthy for Sensitive"
	.align	4
.LC28:
	.string	"Hazardous"
	.align	4
.LC30:
	.string	"Unhealthy"
	.align	4
.LC32:
	.string	"Very Unhealthy"
	.text
	.literal_position
	.literal .LC21, .LC20
	.literal .LC23, .LC22
	.literal .LC25, .LC24
	.literal .LC27, .LC26
	.literal .LC29, .LC28
	.literal .LC31, .LC30
	.literal .LC33, .LC32
	.align	4
	.global	tinyml_get_aqi_category
	.type	tinyml_get_aqi_category, @function
tinyml_get_aqi_category:
.LFB967:
	entry	sp, 32
.LCFI1:
	mov.n	a8, a2
	l32r	a2, .LC21
	bltz	a8, .L15
	movi.n	a9, 0x32
	l32r	a2, .LC23
	bge	a9, a8, .L15
	movi	a9, 0x64
	l32r	a2, .LC25
	bge	a9, a8, .L15
	movi	a9, 0x96
	l32r	a2, .LC27
	bge	a9, a8, .L15
	movi	a9, 0xc8
	l32r	a2, .LC31
	bge	a9, a8, .L15
	movi	a9, 0x12c
	l32r	a2, .LC33
	bge	a9, a8, .L15
	l32r	a2, .LC29
.L15:
	retw.n
.LFE967:
	.size	tinyml_get_aqi_category, .-tinyml_get_aqi_category
	.section	.rodata.str1.4
	.align	4
.LC41:
	.string	"NORMAL"
	.align	4
.LC43:
	.string	"[LCD] NO PAYLOAD"
	.align	4
.LC45:
	.string	"=== AIR QUALITY NODE ===\nCycle: #%u | Status: %s\nPM2.5 Calib: %.1f ug/m3 (Raw: %.1f)\nVN-AQI: %d [%s]\nTemp: %.1f C | RH: %.1f %%\nCO2: %.0f ppm | Gas: %.0f\n"
	.text
	.literal_position
	.literal .LC34, .LC20
	.literal .LC35, .LC22
	.literal .LC36, .LC24
	.literal .LC37, .LC26
	.literal .LC38, .LC28
	.literal .LC39, .LC30
	.literal .LC40, .LC32
	.literal .LC42, .LC41
	.literal .LC44, .LC43
	.literal .LC46, .LC45
	.align	4
	.global	lcd_format_screen_buffer
	.type	lcd_format_screen_buffer, @function
lcd_format_screen_buffer:
.LFB968:
	entry	sp, 96
.LCFI2:
	nsau	a8, a3
	srli	a8, a8, 5
	beqz.n	a3, .L23
	movi.n	a9, 1
	moveqz	a8, a9, a4
	bnez.n	a8, .L23
	bnez.n	a2, .L25
	l32r	a12, .LC44
	mov.n	a11, a4
	mov.n	a10, a3
	call8	snprintf
	j	.L23
.L25:
	l32i	a6, a2, 8
	l32r	a5, .LC34
	bltz	a6, .L26
	movi.n	a8, 0x32
	l32r	a5, .LC35
	bge	a8, a6, .L26
	movi	a8, 0x64
	l32r	a5, .LC36
	bge	a8, a6, .L26
	movi	a8, 0x96
	l32r	a5, .LC37
	bge	a8, a6, .L26
	movi	a8, 0xc8
	l32r	a5, .LC39
	bge	a8, a6, .L26
	movi	a8, 0x12c
	l32r	a5, .LC40
	bge	a8, a6, .L26
	l32r	a5, .LC38
.L26:
	l32i	a7, a2, 32
	beqz.n	a7, .L34
	l8ui	a9, a7, 0
	l32r	a8, .LC42
	moveqz	a7, a8, a9
	j	.L27
.L34:
	l32r	a7, .LC42
.L27:
	l32i.n	a10, a2, 24
	call8	__extendsfdf2
	s32i.n	a10, sp, 48
	s32i.n	a11, sp, 52
	l32i.n	a10, a2, 20
	call8	__extendsfdf2
	s32i.n	a10, sp, 40
	s32i.n	a11, sp, 44
	l32i.n	a10, a2, 16
	call8	__extendsfdf2
	s32i.n	a10, sp, 32
	s32i.n	a11, sp, 36
	l32i.n	a10, a2, 12
	call8	__extendsfdf2
	s32i.n	a10, sp, 24
	s32i.n	a11, sp, 28
	l32i.n	a10, a2, 4
	s32i	a5, sp, 20
	s32i	a6, sp, 16
	call8	__extendsfdf2
	s32i.n	a10, sp, 8
	s32i.n	a11, sp, 12
	l32i.n	a10, a2, 0
	call8	__extendsfdf2
	mov.n	a14, a7
	s32i.n	a10, sp, 0
	mov.n	a10, a3
	s32i.n	a11, sp, 4
	mov.n	a11, a4
	l32i	a13, a2, 28
	l32r	a12, .LC46
	call8	snprintf
.L23:
	memw
	retw.n
.LFE968:
	.size	lcd_format_screen_buffer, .-lcd_format_screen_buffer
	.section	.rodata.str1.4
	.align	4
.LC47:
	.string	"raw_degraded"
	.align	4
.LC49:
	.string	"true"
	.align	4
.LC51:
	.string	"unavailable"
	.align	4
.LC53:
	.string	"false"
	.align	4
.LC55:
	.string	"tinyml"
	.align	4
.LC62:
	.string	"%.2f"
	.align	4
.LC64:
	.string	"null"
	.align	4
.LC66:
	.string	"%u"
	.align	4
.LC68:
	.ascii	"{\"station_"
	.string	"id\":\"%s\",\"timestamp\":%u,\"pm1_raw\":%s,\"pm2_raw\":%s,\"pm25_calibrated\":%s,\"pm10_raw\":%s,\"temp_c\":%s,\"rh_percent\":%s,\"co2_ppm\":%s,\"gas_proxy\":%s,\"aqi\":%s,\"sensor_valid\":%s,\"sensor_faults\":%u,\"correction_mode\":\"%s\",\"anomaly_code\":%u,\"flags\":%u,\"is_backfill\":%s}"
	.section	.rodata
	.align	4
.LC0:
	.word	0
	.word	0
	.word	0
	.word	0
	.word	-1038090240
	.word	0
	.word	1065353216
	.word	0
	.align	4
.LC1:
	.word	1199570688
	.word	1199570688
	.word	1199570688
	.word	1199570688
	.word	1123680256
	.word	1120403456
	.word	1199570688
	.word	1199570688
	.text
	.literal_position
	.literal .LC48, .LC47
	.literal .LC50, .LC49
	.literal .LC52, .LC51
	.literal .LC54, .LC53
	.literal .LC56, .LC55
	.literal .LC60, .LC0
	.literal .LC61, .LC1
	.literal .LC63, .LC62
	.literal .LC65, .LC64
	.literal .LC67, .LC66
	.literal .LC69, .LC68
	.literal .LC70, 2139095039
	.literal .LC71, 1199570688
	.align	4
	.global	mqtt_format_telemetry_json
	.type	mqtt_format_telemetry_json, @function
mqtt_format_telemetry_json:
.LFB970:
	entry	sp, 928
.LCFI3:
	movi.n	a8, 0
	movi.n	a9, 1
	movi.n	a10, 1
	movnez	a10, a8, a4
	movnez	a9, a8, a3
	or	a9, a9, a10
	movi.n	a10, 1
	moveqz	a8, a10, a2
	or	a8, a8, a9
	s32i	a3, sp, 860
	s32i	a4, sp, 852
	s32i	a8, sp, 856
	beqz.n	a8, .L36
.L51:
	movi.n	a2, -1
	j	.L35
.L36:
	l8ui	a9, a2, 13
	slli	a9, a9, 8
	l8ui	a8, a2, 12
	or	a9, a9, a8
	l8ui	a8, a2, 14
	slli	a8, a8, 16
	or	a8, a8, a9
	l8ui	a9, a2, 15
	slli	a9, a9, 24
	or	a8, a9, a8
	l8ui	a9, a2, 31
	s32i	a8, sp, 848
	movi.n	a8, 2
	and	a8, a9, a8
	lsi	f0, sp, 848
	abs.s	f1, f0
	s32i	a8, sp, 864
	l32r	a8, .LC70
	wfr	f2, a8
	ult.s	b0, f2, f1
	bt	b0, .L38
	movi.n	a8, 0
	wfr	f1, a8
	ole.s	b0, f1, f0
	bf	b0, .L38
	l32r	a8, .LC71
	wfr	f1, a8
	ole.s	b0, f0, f1
	bf	b0, .L38
	l8ui	a8, a2, 42
	movi.n	a10, 1
	addi	a8, a8, -2
	l32i	a9, sp, 856
	movnez	a9, a10, a8
	s32i	a9, sp, 856
.L38:
	addi	a10, sp, 64
	movi	a9, 0x2e4
	add.n	a12, a10, a9
	movi	a9, 0x2c4
	add.n	a3, a10, a9
	movi	a9, 0x2a4
	add.n	a15, a10, a9
	mov.n	a6, a12
	l8ui	a8, a2, 5
	addi	a13, sp, 64
	movi	a7, 0x181
	add.n	a7, a13, a7
	slli	a8, a8, 8
	l8ui	a11, a2, 9
	mov.n	a5, a3
	slli	a11, a11, 8
	mov.n	a4, a15
	l8ui	a10, a2, 33
	slli	a10, a10, 8
	s32i	a12, sp, 848
	addi	a12, a12, 32
	l8ui	a9, a2, 17
	slli	a9, a9, 8
	s32i	a12, sp, 868
	l8ui	a12, a2, 21
	slli	a13, a12, 8
	l8ui	a12, a2, 25
	slli	a14, a12, 8
	l8ui	a12, a2, 4
	or	a8, a8, a12
	l8ui	a12, a2, 6
	slli	a12, a12, 16
	or	a12, a12, a8
	l8ui	a8, a2, 8
	or	a8, a11, a8
	l8ui	a11, a2, 10
	slli	a11, a11, 16
	or	a8, a11, a8
	s32i	a8, sp, 876
	l8ui	a8, a2, 32
	or	a8, a10, a8
	l8ui	a10, a2, 34
	slli	a10, a10, 16
	or	a10, a10, a8
	l8ui	a8, a2, 16
	or	a8, a9, a8
	l8ui	a9, a2, 18
	slli	a9, a9, 16
	or	a9, a9, a8
	l8ui	a11, a2, 22
	slli	a11, a11, 16
	l8ui	a8, a2, 20
	or	a8, a13, a8
	or	a8, a11, a8
	l8ui	a11, a2, 24
	or	a11, a14, a11
	l8ui	a14, a2, 26
	slli	a14, a14, 16
	or	a14, a14, a11
	l8ui	a11, a2, 7
	slli	a11, a11, 24
	or	a13, a11, a12
	s32i	a13, sp, 872
	l8ui	a12, a2, 11
	slli	a12, a12, 24
	l32i	a11, sp, 876
	or	a12, a12, a11
	l8ui	a11, a2, 35
	slli	a11, a11, 24
	or	a11, a11, a10
	l8ui	a10, a2, 19
	slli	a10, a10, 24
	or	a10, a10, a9
	l8ui	a9, a2, 23
	slli	a9, a9, 24
	or	a9, a9, a8
	l8ui	a8, a2, 27
	slli	a8, a8, 24
	or	a8, a8, a14
	lsi	f1, sp, 872
	l8ui	a14, a2, 36
	ssi	f1, a6, 0
	s32i.n	a12, a6, 4
	s32i.n	a9, a6, 20
	ssi	f0, a6, 8
	s32i.n	a11, a6, 12
	s32i.n	a10, a6, 16
	s32i.n	a8, a6, 24
	l8ui	a8, a2, 37
	slli	a8, a8, 8
	or	a8, a8, a14
	l8ui	a11, a2, 38
	slli	a11, a11, 16
	or	a11, a11, a8
	l8ui	a10, a2, 39
	slli	a10, a10, 24
	or	a10, a10, a11
	l32r	a9, .LC60
	l32i	a11, a9, 0
	l32i	a12, a9, 4
	s32i	a11, sp, 872
	s32i.n	a10, a6, 28
	l32i	a10, sp, 872
	l32i	a11, a9, 12
	s32i	a12, sp, 876
	s32i	a10, a3, 0
	l32i	a10, sp, 876
	l32i	a13, a9, 24
	s32i	a11, sp, 880
	l32r	a8, .LC61
	l32i	a14, a9, 8
	l32i	a12, a9, 16
	l32i	a11, a9, 20
	s32i	a10, a3, 4
	l32i	a9, a9, 28
	l32i	a10, sp, 880
	s32i	a13, sp, 884
	s32i	a10, a3, 12
	s32i	a14, a3, 8
	s32i	a12, a3, 16
	s32i	a11, a3, 20
	l32i	a13, sp, 884
	s32i	a9, a3, 28
	l32i	a9, a8, 0
	s32i	a9, a15, 0
	l32i	a9, a8, 4
	s32i	a9, a15, 4
	l32i	a9, a8, 8
	l32i	a10, a8, 16
	s32i	a9, a15, 8
	l32i	a9, a8, 12
	s32i	a10, a15, 16
	s32i	a9, a15, 12
	l32i	a10, a8, 24
	l32i	a9, a8, 20
	l32i	a8, a8, 28
	s32i	a13, a3, 24
	s32i	a2, sp, 848
	l32r	a3, .LC65
	l32i	a2, sp, 868
	s32i	a9, a15, 20
	s32i	a10, a15, 24
	s32i	a8, a15, 28
.L43:
	lsi	f0, a6, 0
	abs.s	f1, f0
	ult.s	b0, f2, f1
	bt	b0, .L41
	lsi	f1, a5, 0
	olt.s	b0, f0, f1
	bt	b0, .L41
	lsi	f1, a4, 0
	olt.s	b0, f1, f0
	bt	b0, .L41
	rfr	a10, f0
	call8	__extendsfdf2
	l32r	a12, .LC63
	mov.n	a14, a10
	mov.n	a15, a11
	mov.n	a10, a7
	movi.n	a11, 0x20
	call8	snprintf
	l32r	a8, .LC70
	wfr	f2, a8
	j	.L42
.L41:
	l8ui	a12, a3, 0
	l8ui	a11, a3, 1
	l8ui	a10, a3, 2
	l8ui	a9, a3, 3
	l8ui	a8, a3, 4
	s8i	a12, a7, 0
	s8i	a11, a7, 1
	s8i	a10, a7, 2
	s8i	a9, a7, 3
	s8i	a8, a7, 4
	memw
.L42:
	addi.n	a6, a6, 4
	addi.n	a5, a5, 4
	addi.n	a4, a4, 4
	addi	a7, a7, 32
	bne	a6, a2, .L43
	l32i	a8, sp, 856
	l32i	a2, sp, 848
	beqz.n	a8, .L44
	movi	a8, 0x1f4
	l8ui	a13, a2, 29
	slli	a13, a13, 8
	l8ui	a9, a2, 28
	or	a13, a13, a9
	bltu	a8, a13, .L56
	j	.L45
.L44:
	l8ui	a12, a2, 1
	addi	a8, sp, 64
	slli	a12, a12, 8
	movi	a7, 0x181
	add.n	a7, a8, a7
	l8ui	a11, a2, 0
	addmi	a8, a7, 0x100
	or	a12, a12, a11
	addi	a9, a7, 64
	l32r	a10, .LC65
	l8ui	a11, a2, 2
	slli	a11, a11, 16
	or	a11, a11, a12
	l8ui	a14, a2, 3
	slli	a14, a14, 24
	or	a14, a14, a11
	l8ui	a15, a10, 0
	l8ui	a13, a10, 1
	s8i	a15, a7, 64
	memw
	l8ui	a12, a10, 2
	l8ui	a11, a10, 3
	l32r	a7, .LC52
	l8ui	a10, a10, 4
	s32i	a7, sp, 880
	s8i	a15, a8, 0
	memw
	l32r	a7, .LC54
	s8i	a13, a8, 1
	s8i	a12, a8, 2
	s8i	a11, a8, 3
	s8i	a10, a8, 4
	memw
	l32i	a8, sp, 856
	s32i	a7, sp, 876
	s8i	a13, a9, 1
	s8i	a12, a9, 2
	s8i	a11, a9, 3
	s8i	a10, a9, 4
	s8i	a8, sp, 64
	memw
	j	.L47
.L45:
	addi	a8, sp, 64
	l32r	a12, .LC67
	movi	a10, 0x281
	movi.n	a11, 0x20
	add.n	a10, a8, a10
	call8	snprintf
	j	.L48
.L56:
	l32r	a9, .LC65
	addi	a10, sp, 64
	movi	a8, 0x281
	add.n	a8, a10, a8
	l8ui	a13, a9, 0
	l8ui	a12, a9, 1
	l8ui	a11, a9, 2
	l8ui	a10, a9, 3
	l8ui	a9, a9, 4
	s8i	a13, a8, 0
	s8i	a12, a8, 1
	s8i	a11, a8, 2
	s8i	a10, a8, 3
	s8i	a9, a8, 4
	memw
.L48:
	l8ui	a9, a2, 1
	slli	a9, a9, 8
	l8ui	a8, a2, 0
	or	a9, a9, a8
	l8ui	a8, a2, 2
	slli	a8, a8, 16
	or	a8, a8, a9
	l8ui	a14, a2, 3
	slli	a14, a14, 24
	or	a14, a14, a8
	l8ui	a8, a2, 42
	bnez.n	a8, .L49
	l32r	a9, .LC56
	s32i	a9, sp, 880
	l32r	a9, .LC50
	s8i	a8, sp, 64
	memw
	s32i	a9, sp, 876
	j	.L47
.L49:
	l32r	a8, .LC48
	s32i	a8, sp, 880
	l32r	a8, .LC50
	s32i	a8, sp, 876
	movi.n	a8, 0
	s8i	a8, sp, 64
	memw
.L47:
	addi	a8, sp, 64
	movi	a15, 0x181
	add.n	a15, a8, a15
	movi	a10, 0x80
	l8ui	a8, a2, 41
	add.n	a10, a15, a10
	slli	a8, a8, 8
	addi	a11, a15, 96
	addi	a12, a15, 64
	l8ui	a9, a2, 40
	movi	a6, 0xe0
	or	a8, a8, a9
	movi	a9, 0xa0
	add.n	a9, a15, a9
	s32i	a10, sp, 856
	movi	a7, 0xc0
	addmi	a3, a15, 0x100
	add.n	a6, a15, a6
	add.n	a7, a15, a7
	l8ui	a5, a2, 30
	addi	a4, a15, 32
	l8ui	a2, a2, 31
	l32i	a13, sp, 864
	s32i	a11, sp, 868
	l32r	a10, .LC54
	l32r	a11, .LC50
	movnez	a10, a11, a13
	addi	a13, sp, 64
	s32i	a9, sp, 16
	l32i	a9, sp, 856
	s32i	a8, sp, 36
	s32i	a9, sp, 12
	l32i	a8, sp, 876
	l32i	a9, sp, 868
	s32i	a12, sp, 872
	s32i	a10, sp, 848
	s32i	a8, sp, 32
	s32i	a9, sp, 8
	l32i	a8, sp, 848
	l32i	a9, sp, 872
	l32i	a11, sp, 852
	l32i	a10, sp, 860
	l32r	a12, .LC69
	s32i	a8, sp, 52
	s32i	a2, sp, 48
	s32i	a3, sp, 28
	s32i	a6, sp, 24
	s32i	a7, sp, 20
	s32i	a9, sp, 4
	s32i	a4, sp, 0
	s32i	a5, sp, 44
	l32i	a9, sp, 880
	s32i	a9, sp, 40
	call8	snprintf
	mov.n	a2, a10
	bltz	a10, .L51
	l32i	a8, sp, 852
	saltu	a8, a10, a8
	addi.n	a8, a8, -1
	neg	a8, a8
	extui	a8, a8, 0, 8
	bnez.n	a8, .L51
.L35:
	memw
	retw.n
.LFE970:
	.size	mqtt_format_telemetry_json, .-mqtt_format_telemetry_json
	.literal_position
	.literal .LC72, _ZL18s_transport_sender
	.align	4
	.global	mqtt_set_transport_sender
	.type	mqtt_set_transport_sender, @function
mqtt_set_transport_sender:
.LFB971:
	entry	sp, 32
.LCFI4:
	l32r	a8, .LC72
	s32i	a2, a8, 0
	memw
	retw.n
.LFE971:
	.size	mqtt_set_transport_sender, .-mqtt_set_transport_sender
	.literal_position
	.literal .LC73, _ZL18s_transport_sender
	.literal .LC74, 1699999999
	.align	4
	.global	mqtt_send_telemetry_packet
	.type	mqtt_send_telemetry_packet, @function
mqtt_send_telemetry_packet:
.LFB972:
	entry	sp, 800
.LCFI5:
	nsau	a8, a2
	srli	a8, a8, 5
	beqz.n	a2, .L62
	movi.n	a9, 1
	moveqz	a8, a9, a3
	beqz.n	a8, .L59
.L62:
	movi.n	a2, 0
	j	.L61
.L59:
	l32r	a7, .LC73
	l32i	a8, a7, 0
	beqz.n	a8, .L62
	l8ui	a8, a2, 1
	slli	a8, a8, 8
	l8ui	a9, a2, 0
	or	a8, a8, a9
	l8ui	a9, a2, 2
	slli	a9, a9, 16
	or	a9, a9, a8
	l8ui	a8, a2, 3
	slli	a8, a8, 24
	or	a8, a8, a9
	l32r	a9, .LC74
	bgeu	a9, a8, .L62
	l8ui	a8, a2, 40
	srli	a8, a8, 7
	bnez.n	a8, .L62
	movi	a12, 0x300
	mov.n	a11, sp
	mov.n	a10, a2
	call8	mqtt_format_telemetry_json
	mov.n	a12, a10
	blti	a10, 1, .L62
	l32i	a8, a7, 0
	mov.n	a11, sp
	mov.n	a10, a3
	callx8	a8
	mov.n	a2, a10
.L61:
	retw.n
.LFE972:
	.size	mqtt_send_telemetry_packet, .-mqtt_send_telemetry_packet
	.literal_position
	.literal .LC75, _ZL7s_count
	.literal .LC76, _ZL6s_head
	.literal .LC77, _ZL9s_ringbuf
	.align	4
	.global	offline_ringbuf_push
	.type	offline_ringbuf_push, @function
offline_ringbuf_push:
.LFB976:
	entry	sp, 32
.LCFI6:
	mov.n	a11, a2
	beqz.n	a2, .L68
	l32r	a5, .LC75
	movi	a8, 0x7f
	movi.n	a2, 0
	l32i	a6, a5, 0
	bltu	a8, a6, .L67
	movi.n	a12, 0x2c
	addi.n	a6, a6, 1
	l32r	a2, .LC76
	l32i	a7, a2, 0
	addx4	a8, a7, a7
	addx2	a8, a8, a7
	addi.n	a7, a7, 1
	l32r	a10, .LC77
	extui	a7, a7, 0, 7
	addx4	a10, a8, a10
	call8	memcpy
	s32i	a7, a2, 0
	movi.n	a2, 1
	s32i	a6, a5, 0
	j	.L67
.L68:
.L67:
	memw
	retw.n
.LFE976:
	.size	offline_ringbuf_push, .-offline_ringbuf_push
	.literal_position
	.literal .LC78, _ZL7s_count
	.literal .LC79, _ZL15s_dropped_count
	.literal .LC80, _ZL6s_tail
	.literal .LC81, _ZL6s_head
	.literal .LC82, _ZL9s_ringbuf
	.align	4
	.global	offline_ringbuf_push_overwrite
	.type	offline_ringbuf_push_overwrite, @function
offline_ringbuf_push_overwrite:
.LFB977:
	entry	sp, 32
.LCFI7:
	mov.n	a11, a2
	beqz.n	a2, .L75
	l32r	a6, .LC78
	movi	a8, 0x7f
	l32r	a9, .LC79
	l32i	a4, a6, 0
	l32i	a2, a9, 0
	bltu	a8, a4, .L72
	addi.n	a4, a4, 1
	j	.L73
.L72:
	l32r	a10, .LC80
	addi.n	a2, a2, 1
	l32i	a8, a10, 0
	addi.n	a8, a8, 1
	extui	a8, a8, 0, 7
	s32i	a8, a10, 0
	s32i	a2, a9, 0
.L73:
	movi.n	a12, 0x2c
	l32r	a5, .LC81
	l32i	a7, a5, 0
	addx4	a8, a7, a7
	addx2	a8, a8, a7
	l32r	a9, .LC82
	addx4	a10, a8, a9
	call8	memcpy
	mov.n	a8, a10
	beqz.n	a2, .L74
	l8ui	a9, a10, 31
	movi.n	a10, 4
	or	a9, a9, a10
	s8i	a9, a8, 31
	memw
.L74:
	addi.n	a7, a7, 1
	extui	a7, a7, 0, 7
	movi.n	a2, 1
	s32i	a7, a5, 0
	s32i	a4, a6, 0
	j	.L71
.L75:
.L71:
	memw
	retw.n
.LFE977:
	.size	offline_ringbuf_push_overwrite, .-offline_ringbuf_push_overwrite
	.literal_position
	.literal .LC83, _ZL7s_count
	.literal .LC84, _ZL6s_tail
	.literal .LC85, _ZL9s_ringbuf
	.align	4
	.global	offline_ringbuf_pop
	.type	offline_ringbuf_pop, @function
offline_ringbuf_pop:
.LFB978:
	entry	sp, 32
.LCFI8:
	mov.n	a10, a2
	beqz.n	a2, .L81
	l32r	a5, .LC83
	movi.n	a2, 0
	l32i	a6, a5, 0
	beqz.n	a6, .L80
	movi.n	a12, 0x2c
	addi.n	a6, a6, -1
	l32r	a2, .LC84
	l32i	a7, a2, 0
	addx4	a8, a7, a7
	addx2	a8, a8, a7
	addi.n	a7, a7, 1
	l32r	a11, .LC85
	extui	a7, a7, 0, 7
	addx4	a11, a8, a11
	call8	memcpy
	s32i	a7, a2, 0
	movi.n	a2, 1
	s32i	a6, a5, 0
	j	.L80
.L81:
.L80:
	memw
	retw.n
.LFE978:
	.size	offline_ringbuf_pop, .-offline_ringbuf_pop
	.literal_position
	.literal .LC86, _ZL7s_count
	.literal .LC87, _ZL9s_ringbuf
	.literal .LC88, _ZL6s_tail
	.align	4
	.global	offline_ringbuf_peek
	.type	offline_ringbuf_peek, @function
offline_ringbuf_peek:
.LFB979:
	entry	sp, 32
.LCFI9:
	mov.n	a10, a2
	beqz.n	a2, .L86
	l32r	a8, .LC86
	movi.n	a2, 0
	l32i	a8, a8, 0
	beqz.n	a8, .L85
	movi.n	a12, 0x2c
	movi.n	a2, 1
	l32r	a8, .LC88
	l32i	a9, a8, 0
	addx4	a8, a9, a9
	addx2	a8, a8, a9
	l32r	a11, .LC87
	addx4	a11, a8, a11
	call8	memcpy
	j	.L85
.L86:
.L85:
	retw.n
.LFE979:
	.size	offline_ringbuf_peek, .-offline_ringbuf_peek
	.literal_position
	.literal .LC89, 1699999999
	.literal .LC90, _ZL7s_count
	.literal .LC91, _ZL6s_tail
	.literal .LC92, _ZL9s_ringbuf
	.literal .LC94, -1700000001
	.literal .LC95, -1700000000
	.align	4
	.global	offline_ringbuf_sync_clock
	.type	offline_ringbuf_sync_clock, @function
offline_ringbuf_sync_clock:
.LFB980:
	entry	sp, 32
.LCFI10:
	l32r	a5, .LC89
	bltu	a5, a2, .L89
	saltu	a8, a5, a3
	addi.n	a8, a8, -1
	neg	a8, a8
	extui	a8, a8, 0, 8
	bnez.n	a8, .L89
	l32r	a8, .LC90
	saltu	a4, a3, a2
	neg	a4, a4
	sub	a15, a3, a2
	l32i	a11, a8, 0
	beqz.n	a11, .L89
	movi	a2, -0x81
	l32r	a8, .LC91
	l32r	a3, .LC92
	l32i	a13, a8, 0
	l32r	a6, .LC95
	loop	a11, .L96_LEND
.L96:
	extui	a9, a13, 0, 7
	addx4	a8, a9, a9
	addx2	a8, a8, a9
	addx4	a8, a8, a3
	l32i	a8, a8, 0
	slli	a14, a9, 2
	add.n	a10, a8, a15
	saltu	a12, a10, a8
	add.n	a7, a4, a12
	add.n	a12, a10, a6
	bltu	a5, a8, .L92
	addi.n	a8, a7, -1
	bgeu	a12, a6, .L94
	mov.n	a8, a7
.L94:
	bnez.n	a8, .L92
	add.n	a8, a14, a9
	addx2	a8, a8, a9
	l32r	a9, .LC94
	addx4	a8, a8, a3
	bltu	a9, a12, .L92
	l16ui	a9, a8, 40
	and	a9, a9, a2
	s32i	a10, a8, 0
	s16i	a9, a8, 40
	memw
.L92:
	addi.n	a13, a13, 1
	.L96_LEND:
.L89:
	memw
	retw.n
.LFE980:
	.size	offline_ringbuf_sync_clock, .-offline_ringbuf_sync_clock
	.literal_position
	.literal .LC96, _ZL7s_count
	.align	4
	.global	offline_ringbuf_count
	.type	offline_ringbuf_count, @function
offline_ringbuf_count:
.LFB981:
	entry	sp, 32
.LCFI11:
	l32r	a8, .LC96
	l32i	a2, a8, 0
	retw.n
.LFE981:
	.size	offline_ringbuf_count, .-offline_ringbuf_count
	.align	4
	.global	offline_ringbuf_capacity
	.type	offline_ringbuf_capacity, @function
offline_ringbuf_capacity:
.LFB982:
	entry	sp, 32
.LCFI12:
	movi	a2, 0x80
	retw.n
.LFE982:
	.size	offline_ringbuf_capacity, .-offline_ringbuf_capacity
	.literal_position
	.literal .LC97, _ZL7s_count
	.align	4
	.global	offline_ringbuf_is_empty
	.type	offline_ringbuf_is_empty, @function
offline_ringbuf_is_empty:
.LFB983:
	entry	sp, 32
.LCFI13:
	l32r	a8, .LC97
	l32i	a2, a8, 0
	nsau	a2, a2
	srli	a2, a2, 5
	retw.n
.LFE983:
	.size	offline_ringbuf_is_empty, .-offline_ringbuf_is_empty
	.literal_position
	.literal .LC98, _ZL7s_count
	.align	4
	.global	offline_ringbuf_is_full
	.type	offline_ringbuf_is_full, @function
offline_ringbuf_is_full:
.LFB984:
	entry	sp, 32
.LCFI14:
	l32r	a8, .LC98
	movi	a2, 0x7f
	l32i	a8, a8, 0
	saltu	a2, a2, a8
	retw.n
.LFE984:
	.size	offline_ringbuf_is_full, .-offline_ringbuf_is_full
	.literal_position
	.literal .LC99, _ZL6s_head
	.literal .LC100, _ZL6s_tail
	.literal .LC101, _ZL7s_count
	.literal .LC102, _ZL15s_dropped_count
	.align	4
	.global	offline_ringbuf_clear
	.type	offline_ringbuf_clear, @function
offline_ringbuf_clear:
.LFB985:
	entry	sp, 32
.LCFI15:
	l32r	a9, .LC99
	movi.n	a8, 0
	s32i	a8, a9, 0
	l32r	a9, .LC100
	s32i	a8, a9, 0
	l32r	a9, .LC101
	s32i	a8, a9, 0
	l32r	a9, .LC102
	s32i	a8, a9, 0
	memw
	retw.n
.LFE985:
	.size	offline_ringbuf_clear, .-offline_ringbuf_clear
	.literal_position
	.literal .LC103, _ZL15s_dropped_count
	.align	4
	.global	offline_ringbuf_dropped_count
	.type	offline_ringbuf_dropped_count, @function
offline_ringbuf_dropped_count:
.LFB986:
	entry	sp, 32
.LCFI16:
	l32r	a8, .LC103
	l32i	a2, a8, 0
	retw.n
.LFE986:
	.size	offline_ringbuf_dropped_count, .-offline_ringbuf_dropped_count
	.literal_position
	.literal .LC104, _ZL15s_dropped_count
	.align	4
	.global	offline_ringbuf_reset_dropped
	.type	offline_ringbuf_reset_dropped, @function
offline_ringbuf_reset_dropped:
.LFB987:
	entry	sp, 32
.LCFI17:
	l32r	a8, .LC104
	movi.n	a9, 0
	s32i	a9, a8, 0
	memw
	retw.n
.LFE987:
	.size	offline_ringbuf_reset_dropped, .-offline_ringbuf_reset_dropped
	.section	.text.startup,"ax",@progbits
	.literal_position
	.literal .LC105, _ZL9s_ringbuf+32
	.literal .LC109, 2143289344
	.align	4
	.type	_GLOBAL__sub_I_tinyml_compute_vn_aqi, @function
_GLOBAL__sub_I_tinyml_compute_vn_aqi:
.LFB1139:
	entry	sp, 32
.LCFI18:
	l32r	a8, .LC105
	movi.n	a12, 0
	movi	a11, 0x100
	movi	a9, 0x80
	l32r	a10, .LC109
	loop	a9, .L111_LEND
.L111:
	s32i.n	a10, a8, 0
	s32i.n	a10, a8, 4
	s16i	a12, a8, 8
	s16i	a11, a8, 10
	memw
	addi	a8, a8, 44
	.L111_LEND:
	memw
	retw.n
.LFE1139:
	.size	_GLOBAL__sub_I_tinyml_compute_vn_aqi, .-_GLOBAL__sub_I_tinyml_compute_vn_aqi
	.section	.ctors,"aw",@progbits
	.align	4
	.word	_GLOBAL__sub_I_tinyml_compute_vn_aqi
	.section	.rtc.data,"aw"
	.align	4
	.type	_ZL15s_dropped_count, @object
	.size	_ZL15s_dropped_count, 4
_ZL15s_dropped_count:
	.zero	4
	.align	4
	.type	_ZL7s_count, @object
	.size	_ZL7s_count, 4
_ZL7s_count:
	.zero	4
	.align	4
	.type	_ZL6s_tail, @object
	.size	_ZL6s_tail, 4
_ZL6s_tail:
	.zero	4
	.align	4
	.type	_ZL6s_head, @object
	.size	_ZL6s_head, 4
_ZL6s_head:
	.zero	4
	.align	4
	.type	_ZL9s_ringbuf, @object
	.size	_ZL9s_ringbuf, 5632
_ZL9s_ringbuf:
	.zero	5632
	.local	_ZL18s_transport_sender
	.comm	_ZL18s_transport_sender,4,4
	.section	.rodata
	.align	4
	.type	_ZL16QCVN_BREAKPOINTS, @object
	.size	_ZL16QCVN_BREAKPOINTS, 112
_ZL16QCVN_BREAKPOINTS:
	.word	0
	.word	1103626240
	.word	0
	.word	1112014848
	.word	1103626240
	.word	1112014848
	.word	1112014848
	.word	1120403456
	.word	1112014848
	.word	1117782016
	.word	1120403456
	.word	1125515264
	.word	1117782016
	.word	1125515264
	.word	1125515264
	.word	1128792064
	.word	1125515264
	.word	1132068864
	.word	1128792064
	.word	1133903872
	.word	1132068864
	.word	1135542272
	.word	1133903872
	.word	1137180672
	.word	1135542272
	.word	1140457472
	.word	1137180672
	.word	1140457472
	.section	.eh_frame,"a",@progbits
.Lframe1:
	.4byte	.LECIE1-.LSCIE1
.LSCIE1:
	.4byte	0
	.byte	0x3
	.string	""
	.uleb128 0x1
	.sleb128 -4
	.uleb128 0
	.byte	0xc
	.uleb128 0x1
	.uleb128 0
	.align	4
.LECIE1:
.LSFDE1:
	.4byte	.LEFDE1-.LASFDE1
.LASFDE1:
	.4byte	.LASFDE1-.Lframe1
	.4byte	.LFB972
	.4byte	.LFE972-.LFB972
	.byte	0x4
	.4byte	.LCFI5-.LFB972
	.byte	0xe
	.uleb128 0x320
	.align	4
.LEFDE1:
	.global	__extendsfdf2
	.global	__divsf3
	.ident	"GCC: (crosstool-NG esp-14.2.0_20260121) 14.2.0"
