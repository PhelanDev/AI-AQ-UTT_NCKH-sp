	.file	"display_mqtt_hal.cpp"
	.text
	.global	__divsf3
	.literal_position
	.literal .LC2, 0x43af0000
	.literal .LC3, 0x437a0000
	.literal .LC4, 0x41c80000
	.literal .LC5, 0x42480000
	.literal .LC6, 0x42a00000
	.literal .LC7, 0x43160000
	.literal .LC8, 0x43fa0000
	.literal .LC9, 0x7f7fffff
	.literal .LC10, 0x00000000
	.literal .LC11, _ZL16QCVN_BREAKPOINTS
	.align	4
	.global	tinyml_compute_vn_aqi
	.type	tinyml_compute_vn_aqi, @function
tinyml_compute_vn_aqi:
.LFB865:
	entry	sp, 48
.LCFI0:
	wfr	f0, a2
	l32r	a2, .LC9
	abs.s	f1, f0
	wfr	f2, a2
	ult.s	b0, f2, f1
	bt	b0, .L6
	l32r	a2, .LC10
	wfr	f1, a2
	olt.s	b0, f0, f1
	bt	b0, .L6
	ole.s	b0, f0, f1
	movi.n	a2, 0
	bt	b0, .L1
	l32r	a3, .LC8
	movi	a2, 0x1f4
	wfr	f1, a3
	ole.s	b0, f1, f0
	bt	b0, .L1
	l32r	a2, .LC4
	wfr	f1, a2
	ole.s	b0, f0, f1
	bt	b0, .L9
	l32r	a2, .LC5
	wfr	f1, a2
	ole.s	b0, f0, f1
	bt	b0, .L10
	l32r	a2, .LC6
	wfr	f1, a2
	ole.s	b0, f0, f1
	bt	b0, .L11
	l32r	a2, .LC7
	wfr	f1, a2
	ole.s	b0, f0, f1
	bt	b0, .L12
	l32r	a2, .LC3
	wfr	f1, a2
	ole.s	b0, f0, f1
	bt	b0, .L13
	l32r	a2, .LC2
	wfr	f1, a2
	ole.s	b0, f0, f1
	bt	b0, .L14
	wfr	f1, a3
	ole.s	b0, f0, f1
	bf	b0, .L17
	movi.n	a2, 6
	j	.L3
.L9:
	mov.n	a3, a2
	movi.n	a2, 0
	j	.L3
.L10:
	mov.n	a3, a2
	movi.n	a2, 1
	j	.L3
.L11:
	mov.n	a3, a2
	movi.n	a2, 2
	j	.L3
.L12:
	mov.n	a3, a2
	movi.n	a2, 3
	j	.L3
.L13:
	mov.n	a3, a2
	movi.n	a2, 4
	j	.L3
.L14:
	mov.n	a3, a2
	movi.n	a2, 5
.L3:
	slli	a8, a2, 4
	l32r	a2, .LC11
	ssi	f0, sp, 8
	add.n	a2, a2, a8
	lsi	f3, a2, 0
	lsi	f2, a2, 8
	lsi	f4, a2, 12
	sub.s	f1, f1, f3
	sub.s	f4, f4, f2
	ssi	f2, sp, 4
	ssi	f3, sp, 0
	rfr	a11, f1
	rfr	a10, f4
	call8	__divsf3
	lsi	f3, sp, 0
	lsi	f0, sp, 8
	lsi	f2, sp, 4
	sub.s	f0, f0, f3
	wfr	f1, a10
	madd.s	f2, f1, f0
	rfr	a10, f2
	call8	roundf
	wfr	f2, a10
	trunc.s	a2, f2, 0
	movi	a8, 0x1f4
	min	a2, a2, a8
	movi.n	a8, 0
	max	a2, a2, a8
	j	.L1
.L6:
	movi.n	a2, -1
	j	.L1
.L17:
	movi	a2, 0x1f4
.L1:
	retw.n
.LFE865:
	.size	tinyml_compute_vn_aqi, .-tinyml_compute_vn_aqi
	.section	.rodata.str1.4,"aMS",@progbits,1
	.align	4
.LC12:
	.string	"Unhealthy"
	.align	4
.LC14:
	.string	"Hazardous"
	.align	4
.LC16:
	.string	"Unavailable"
	.align	4
.LC18:
	.string	"Good"
	.align	4
.LC20:
	.string	"Unhealthy for Sensitive"
	.align	4
.LC22:
	.string	"Moderate"
	.align	4
.LC24:
	.string	"Very Unhealthy"
	.text
	.literal_position
	.literal .LC13, .LC12
	.literal .LC15, .LC14
	.literal .LC17, .LC16
	.literal .LC19, .LC18
	.literal .LC21, .LC20
	.literal .LC23, .LC22
	.literal .LC25, .LC24
	.align	4
	.global	tinyml_get_aqi_category
	.type	tinyml_get_aqi_category, @function
tinyml_get_aqi_category:
.LFB866:
	entry	sp, 32
.LCFI1:
	l32r	a8, .LC17
	bltz	a2, .L19
	movi.n	a9, 0x32
	l32r	a8, .LC19
	bge	a9, a2, .L19
	movi	a9, 0x64
	l32r	a8, .LC23
	bge	a9, a2, .L19
	movi	a9, 0x96
	l32r	a8, .LC21
	bge	a9, a2, .L19
	movi	a9, 0xc8
	l32r	a8, .LC13
	bge	a9, a2, .L19
	movi	a9, 0x12c
	l32r	a8, .LC15
	blt	a9, a2, .L19
	l32r	a8, .LC25
.L19:
	mov.n	a2, a8
	retw.n
.LFE866:
	.size	tinyml_get_aqi_category, .-tinyml_get_aqi_category
	.section	.rodata.str1.4
	.align	4
.LC33:
	.string	"NORMAL"
	.align	4
.LC35:
	.string	"[LCD] NO PAYLOAD"
	.align	4
.LC37:
	.string	"=== AIR QUALITY NODE ===\nCycle: #%u | Status: %s\nPM2.5 Calib: %.1f ug/m3 (Raw: %.1f)\nVN-AQI: %d [%s]\nTemp: %.1f C | RH: %.1f %%\nCO2: %.0f ppm | Gas: %.0f\n"
	.global	__extendsfdf2
	.text
	.literal_position
	.literal .LC26, .LC22
	.literal .LC27, .LC20
	.literal .LC28, .LC12
	.literal .LC29, .LC14
	.literal .LC30, .LC18
	.literal .LC31, .LC16
	.literal .LC32, .LC24
	.literal .LC34, .LC33
	.literal .LC36, .LC35
	.literal .LC38, .LC37
	.align	4
	.global	lcd_format_screen_buffer
	.type	lcd_format_screen_buffer, @function
lcd_format_screen_buffer:
.LFB867:
	entry	sp, 96
.LCFI2:
	movi.n	a9, 1
	movi.n	a8, 0
	moveqz	a8, a9, a3
	extui	a8, a8, 0, 8
	bnez.n	a8, .L27
	moveqz	a8, a9, a4
	bnez.n	a8, .L27
	bnez.n	a2, .L29
	l32r	a12, .LC36
	mov.n	a11, a4
	mov.n	a10, a3
	call8	snprintf
	j	.L27
.L29:
	l32i.n	a6, a2, 8
	l32r	a7, .LC31
	bltz	a6, .L30
	movi.n	a5, 0x32
	l32r	a7, .LC30
	bge	a5, a6, .L30
	movi	a5, 0x64
	l32r	a7, .LC26
	bge	a5, a6, .L30
	movi	a5, 0x96
	l32r	a7, .LC27
	bge	a5, a6, .L30
	movi	a5, 0xc8
	l32r	a7, .LC28
	bge	a5, a6, .L30
	movi	a5, 0x12c
	l32r	a7, .LC29
	blt	a5, a6, .L30
	l32r	a7, .LC32
.L30:
	l32i.n	a5, a2, 32
	beqz.n	a5, .L38
	l8ui	a9, a5, 0
	l32r	a8, .LC34
	moveqz	a5, a8, a9
	j	.L31
.L38:
	l32r	a5, .LC34
.L31:
	l32i.n	a10, a2, 24
	call8	__extendsfdf2
	s32i.n	a10, sp, 48
	l32i.n	a10, a2, 20
	s32i.n	a11, sp, 52
	call8	__extendsfdf2
	s32i.n	a10, sp, 40
	l32i.n	a10, a2, 16
	s32i.n	a11, sp, 44
	call8	__extendsfdf2
	s32i.n	a10, sp, 32
	l32i.n	a10, a2, 12
	s32i.n	a11, sp, 36
	call8	__extendsfdf2
	s32i.n	a10, sp, 24
	l32i.n	a10, a2, 4
	s32i.n	a11, sp, 28
	s32i.n	a7, sp, 20
	s32i.n	a6, sp, 16
	call8	__extendsfdf2
	s32i.n	a10, sp, 8
	l32i.n	a10, a2, 0
	s32i.n	a11, sp, 12
	call8	__extendsfdf2
	l32i.n	a13, a2, 28
	l32r	a12, .LC38
	s32i.n	a10, sp, 0
	s32i.n	a11, sp, 4
	mov.n	a14, a5
	mov.n	a11, a4
	mov.n	a10, a3
	call8	snprintf
.L27:
	retw.n
.LFE867:
	.size	lcd_format_screen_buffer, .-lcd_format_screen_buffer
	.section	.rodata.str1.4
	.align	4
.LC39:
	.string	"unavailable"
	.align	4
.LC41:
	.string	"false"
	.align	4
.LC43:
	.string	"true"
	.align	4
.LC45:
	.string	"tinyml"
	.align	4
.LC47:
	.string	"raw_degraded"
	.align	4
.LC54:
	.string	"%.2f"
	.align	4
.LC56:
	.string	"null"
	.align	4
.LC58:
	.string	"%u"
	.align	4
.LC60:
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
	.literal .LC40, .LC39
	.literal .LC42, .LC41
	.literal .LC44, .LC43
	.literal .LC46, .LC45
	.literal .LC48, .LC47
	.literal .LC49, 0x7f7fffff
	.literal .LC50, 0x00000000
	.literal .LC51, 0x477fff00
	.literal .LC52, .LC0
	.literal .LC53, .LC1
	.literal .LC55, .LC54
	.literal .LC57, .LC56
	.literal .LC59, .LC58
	.literal .LC61, .LC60
	.align	4
	.global	mqtt_format_telemetry_json
	.type	mqtt_format_telemetry_json, @function
mqtt_format_telemetry_json:
.LFB869:
	entry	sp, 960
.LCFI3:
	s32i	a3, sp, 864
	s32i	a4, sp, 856
	movi.n	a5, 0
	l32i	a8, sp, 864
	l32i	a9, sp, 856
	movi.n	a6, 1
	mov.n	a3, a5
	mov.n	a4, a5
	moveqz	a3, a6, a8
	moveqz	a4, a6, a9
	or	a3, a3, a4
	moveqz	a5, a6, a2
	or	a5, a5, a3
	s32i	a5, sp, 852
	beqz.n	a5, .L41
.L53:
	movi.n	a2, -1
	j	.L40
.L41:
	l8ui	a5, a2, 13
	l8ui	a7, a2, 12
	l8ui	a4, a2, 14
	l8ui	a3, a2, 15
	slli	a5, a5, 8
	or	a5, a5, a7
	slli	a4, a4, 16
	or	a4, a4, a5
	slli	a3, a3, 24
	or	a3, a3, a4
	l32r	a10, .LC49
	l8ui	a4, a2, 31
	wfr	f0, a3
	movi.n	a9, 2
	wfr	f2, a10
	abs.s	f1, f0
	and	a9, a4, a9
	s32i	a9, sp, 868
	ult.s	b0, f2, f1
	bt	b0, .L43
	l32r	a3, .LC50
	wfr	f1, a3
	ole.s	b0, f1, f0
	bf	b0, .L43
	l32r	a3, .LC51
	wfr	f1, a3
	ole.s	b0, f0, f1
	bf	b0, .L43
	l8ui	a3, a2, 42
	l32i	a4, sp, 852
	addi	a3, a3, -2
	movnez	a4, a6, a3
	s32i	a4, sp, 852
.L43:
	l8ui	a5, a2, 4
	l8ui	a11, a2, 5
	l8ui	a10, a2, 9
	l8ui	a9, a2, 33
	l8ui	a8, a2, 17
	l8ui	a7, a2, 21
	l8ui	a6, a2, 25
	s32i	a5, sp, 848
	l8ui	a12, a2, 8
	l8ui	a5, a2, 6
	s32i	a12, sp, 872
	l8ui	a13, a2, 32
	l8ui	a4, a2, 10
	s32i	a13, sp, 876
	l8ui	a14, a2, 16
	l8ui	a3, a2, 34
	s32i	a14, sp, 884
	l8ui	a15, a2, 20
	l8ui	a12, a2, 18
	s32i	a15, sp, 892
	l8ui	a14, a2, 24
	l8ui	a13, a2, 22
	s32i	a14, sp, 900
	l8ui	a15, a2, 7
	l8ui	a14, a2, 26
	s32i	a15, sp, 860
	l8ui	a15, a2, 11
	slli	a11, a11, 8
	s32i	a15, sp, 912
	l8ui	a15, a2, 35
	slli	a10, a10, 8
	s32i	a15, sp, 880
	l8ui	a15, a2, 19
	slli	a9, a9, 8
	s32i	a15, sp, 888
	l8ui	a15, a2, 23
	slli	a8, a8, 8
	s32i	a15, sp, 896
	l8ui	a15, a2, 27
	slli	a4, a4, 16
	s32i	a15, sp, 904
	l32i	a15, sp, 848
	slli	a7, a7, 8
	or	a11, a11, a15
	l32i	a15, sp, 872
	slli	a5, a5, 16
	or	a10, a10, a15
	l32i	a15, sp, 876
	or	a4, a4, a10
	or	a9, a9, a15
	l32i	a15, sp, 884
	l32i	a10, sp, 880
	or	a8, a8, a15
	l32i	a15, sp, 892
	or	a5, a5, a11
	slli	a3, a3, 16
	l32i	a11, sp, 860
	or	a7, a7, a15
	l32i	a15, sp, 900
	s32i	a4, sp, 860
	or	a9, a3, a9
	l32i	a4, sp, 912
	slli	a3, a10, 24
	slli	a6, a6, 8
	l32i	a10, sp, 904
	s32i	a5, sp, 848
	or	a6, a6, a15
	slli	a5, a11, 24
	slli	a14, a14, 16
	l32i	a11, sp, 888
	slli	a15, a4, 24
	slli	a12, a12, 16
	l32i	a4, sp, 896
	or	a6, a14, a6
	slli	a14, a10, 24
	l32i	a10, sp, 848
	or	a8, a12, a8
	slli	a13, a13, 16
	slli	a12, a11, 24
	movi	a11, 0x324
	or	a7, a13, a7
	slli	a13, a4, 24
	add.n	a4, sp, a11
	or	a11, a5, a10
	l32i	a5, sp, 860
	or	a9, a3, a9
	or	a10, a15, a5
	or	a12, a12, a8
	or	a7, a13, a7
	or	a6, a14, a6
	l8ui	a15, a2, 36
	s32i.n	a11, a4, 0
	s32i.n	a10, a4, 4
	s32i.n	a9, a4, 12
	s32i.n	a12, a4, 16
	s32i.n	a6, a4, 24
	ssi	f0, a4, 8
	s32i.n	a7, a4, 20
	l8ui	a3, a2, 37
	l32r	a5, .LC52
	slli	a3, a3, 8
	l32r	a6, .LC53
	or	a3, a3, a15
	l8ui	a8, a2, 38
	l8ui	a7, a2, 39
	l32i.n	a15, a5, 0
	l32i.n	a14, a5, 4
	l32i.n	a13, a5, 8
	l32i.n	a12, a5, 12
	l32i.n	a11, a5, 16
	l32i.n	a10, a5, 20
	l32i.n	a9, a5, 24
	l32i.n	a5, a5, 28
	slli	a8, a8, 16
	s32i	a5, sp, 848
	movi	a5, 0x304
	s32i	a9, sp, 860
	or	a8, a8, a3
	add.n	a3, sp, a5
	addi	a9, sp, 64
	s32i.n	a15, a3, 0
	s32i.n	a14, a3, 4
	l32i.n	a15, a6, 12
	l32i.n	a14, a6, 8
	s32i.n	a13, a3, 8
	s32i.n	a12, a3, 12
	l32i.n	a13, a6, 4
	l32i.n	a12, a6, 0
	s32i.n	a11, a3, 16
	s32i.n	a10, a3, 20
	l32i	a11, sp, 848
	l32i	a10, sp, 860
	slli	a7, a7, 24
	movi	a5, 0x2a4
	add.n	a5, a9, a5
	or	a7, a7, a8
	l32i.n	a8, a6, 16
	s32i.n	a7, a4, 28
	s32i.n	a12, a5, 0
	s32i.n	a13, a5, 4
	s32i.n	a14, a5, 8
	s32i.n	a15, a5, 12
	s32i.n	a10, a3, 24
	s32i.n	a11, a3, 28
	l32i.n	a9, a6, 20
	s32i.n	a8, a5, 16
	l32i.n	a7, a6, 28
	l32i.n	a8, a6, 24
	s32i.n	a7, a5, 28
	s32i.n	a9, a5, 20
	s32i.n	a8, a5, 24
	l32r	a6, .LC57
	movi	a5, 0x1c1
	add.n	a7, sp, a5
	movi.n	a5, 0
.L48:
	add.n	a8, a4, a5
	lsi	f0, a8, 0
	add.n	a8, a3, a5
	abs.s	f1, f0
	ult.s	b0, f2, f1
	bt	b0, .L46
	lsi	f1, a8, 0
	addi	a10, sp, 64
	olt.s	b0, f0, f1
	add.n	a9, a10, a5
	bt	b0, .L46
	lsi	f1, a9, 676
	olt.s	b0, f1, f0
	bt	b0, .L46
	rfr	a10, f0
	ssi	f2, sp, 908
	call8	__extendsfdf2
	l32r	a12, .LC55
	mov.n	a14, a10
	mov.n	a15, a11
	mov.n	a10, a7
	movi.n	a11, 0x20
	call8	snprintf
	lsi	f2, sp, 908
	j	.L47
.L46:
	l8ui	a12, a6, 0
	l8ui	a11, a6, 1
	l8ui	a10, a6, 2
	l8ui	a9, a6, 3
	l8ui	a8, a6, 4
	s8i	a12, a7, 0
	s8i	a11, a7, 1
	s8i	a10, a7, 2
	s8i	a9, a7, 3
	s8i	a8, a7, 4
.L47:
	addi.n	a5, a5, 4
	addi	a7, a7, 32
	bnei	a5, 32, .L48
	l32i	a13, sp, 852
	bnez.n	a13, .L49
	l32r	a4, .LC57
	l8ui	a5, a2, 1
	l8ui	a14, a2, 0
	l8ui	a3, a2, 2
	movi	a6, 0x181
	addi	a15, sp, 64
	add.n	a6, a15, a6
	l8ui	a13, a4, 0
	l8ui	a12, a4, 1
	l8ui	a11, a4, 2
	l8ui	a10, a4, 3
	l8ui	a9, a4, 4
	l8ui	a8, a2, 3
	slli	a5, a5, 8
	addmi	a4, a6, 0x100
	or	a5, a5, a14
	slli	a3, a3, 16
	or	a3, a3, a5
	slli	a14, a8, 24
	s8i	a13, a4, 0
	s8i	a12, a4, 1
	s8i	a11, a4, 2
	s8i	a10, a4, 3
	s8i	a9, a4, 4
	l32r	a5, .LC40
	l32i	a4, sp, 852
	l32r	a8, .LC42
	s8i	a13, a6, 64
	s8i	a12, a6, 65
	s8i	a11, a6, 66
	s8i	a10, a6, 67
	s8i	a9, a6, 68
	s8i	a4, sp, 64
	or	a14, a14, a3
	s32i	a5, sp, 848
	s32i	a8, sp, 860
	j	.L50
.L54:
	movi	a10, 0x281
	addi	a9, sp, 64
	l32r	a12, .LC59
	mov.n	a11, a5
	add.n	a10, a9, a10
	call8	snprintf
.L55:
	l8ui	a4, a2, 1
	l8ui	a14, a2, 0
	l8ui	a3, a2, 2
	l8ui	a5, a2, 3
	slli	a4, a4, 8
	or	a4, a4, a14
	slli	a14, a3, 16
	or	a3, a14, a4
	l8ui	a13, a2, 42
	slli	a14, a5, 24
	l32r	a4, .LC46
	l32r	a5, .LC48
	l32r	a10, .LC44
	movnez	a4, a5, a13
	s32i	a4, sp, 848
	movi.n	a4, 0
	s32i	a10, sp, 860
	s8i	a4, sp, 64
	or	a14, a14, a3
.L50:
	addi	a11, sp, 64
	movi	a15, 0x181
	add.n	a15, a11, a15
	movi	a11, 0xe0
	add.n	a11, a15, a11
	addi	a13, a15, 32
	l8ui	a3, a2, 40
	l8ui	a8, a2, 41
	l8ui	a6, a2, 30
	l32r	a9, .LC44
	l8ui	a2, a2, 31
	s32i.n	a11, sp, 24
	s32i.n	a13, sp, 0
	l32i	a11, sp, 868
	l32r	a13, .LC42
	movi	a10, 0x80
	moveqz	a9, a13, a11
	l32i	a11, sp, 860
	add.n	a10, a15, a10
	s32i.n	a2, sp, 48
	slli	a8, a8, 8
	movi	a7, 0xc0
	movi	a2, 0xa0
	or	a8, a8, a3
	add.n	a2, a15, a2
	addi	a3, a15, 64
	add.n	a7, a15, a7
	addi	a4, a15, 96
	s32i.n	a9, sp, 52
	s32i.n	a11, sp, 32
	l32i	a9, sp, 848
	s32i.n	a10, sp, 12
	l32r	a12, .LC61
	l32i	a11, sp, 856
	l32i	a10, sp, 864
	addmi	a5, a15, 0x100
	s32i.n	a2, sp, 16
	s32i.n	a3, sp, 4
	s32i.n	a7, sp, 20
	s32i.n	a4, sp, 8
	addi	a13, sp, 64
	s32i.n	a9, sp, 40
	s32i.n	a8, sp, 36
	s32i.n	a5, sp, 28
	s32i.n	a6, sp, 44
	call8	snprintf
	l32i	a3, sp, 856
	mov.n	a2, a10
	bltu	a10, a3, .L40
	j	.L53
.L49:
	l8ui	a13, a2, 29
	l8ui	a3, a2, 28
	slli	a13, a13, 8
	or	a13, a13, a3
	movi	a3, 0x1f4
	bgeu	a3, a13, .L54
	l32r	a3, .LC57
	addi	a9, sp, 64
	l8ui	a8, a3, 0
	l8ui	a7, a3, 1
	l8ui	a6, a3, 2
	l8ui	a5, a3, 3
	l8ui	a4, a3, 4
	movi	a3, 0x281
	add.n	a3, a9, a3
	s8i	a8, a3, 0
	s8i	a7, a3, 1
	s8i	a6, a3, 2
	s8i	a5, a3, 3
	s8i	a4, a3, 4
	j	.L55
.L40:
	retw.n
.LFE869:
	.size	mqtt_format_telemetry_json, .-mqtt_format_telemetry_json
	.literal_position
	.literal .LC62, _ZL18s_transport_sender
	.align	4
	.global	mqtt_set_transport_sender
	.type	mqtt_set_transport_sender, @function
mqtt_set_transport_sender:
.LFB870:
	entry	sp, 32
.LCFI4:
	l32r	a8, .LC62
	s32i.n	a2, a8, 0
	retw.n
.LFE870:
	.size	mqtt_set_transport_sender, .-mqtt_set_transport_sender
	.literal_position
	.literal .LC63, _ZL18s_transport_sender
	.literal .LC64, 1699999999
	.align	4
	.global	mqtt_send_telemetry_packet
	.type	mqtt_send_telemetry_packet, @function
mqtt_send_telemetry_packet:
.LFB871:
	entry	sp, 800
.LCFI5:
	movi.n	a9, 1
	movi.n	a8, 0
	moveqz	a8, a9, a2
	extui	a8, a8, 0, 8
	bnez.n	a8, .L66
	moveqz	a8, a9, a3
	beqz.n	a8, .L63
.L66:
	movi.n	a2, 0
	j	.L65
.L63:
	l32r	a4, .LC63
	l32i.n	a8, a4, 0
	beqz.n	a8, .L66
	l8ui	a10, a2, 1
	l8ui	a11, a2, 0
	l8ui	a9, a2, 2
	slli	a10, a10, 8
	l8ui	a8, a2, 3
	or	a10, a10, a11
	slli	a9, a9, 16
	or	a9, a9, a10
	slli	a8, a8, 24
	l32r	a10, .LC64
	or	a8, a8, a9
	bgeu	a10, a8, .L66
	l8ui	a8, a2, 40
	srli	a8, a8, 7
	bnez.n	a8, .L66
	movi	a12, 0x300
	mov.n	a11, sp
	mov.n	a10, a2
	call8	mqtt_format_telemetry_json
	blti	a10, 1, .L66
	l32i.n	a2, a4, 0
	mov.n	a12, a10
	mov.n	a11, sp
	mov.n	a10, a3
	callx8	a2
	mov.n	a2, a10
.L65:
	retw.n
.LFE871:
	.size	mqtt_send_telemetry_packet, .-mqtt_send_telemetry_packet
	.literal_position
	.literal .LC65, _ZL7s_count
	.literal .LC66, _ZL6s_head
	.literal .LC67, _ZL9s_ringbuf
	.align	4
	.global	offline_ringbuf_push
	.type	offline_ringbuf_push, @function
offline_ringbuf_push:
.LFB875:
	entry	sp, 32
.LCFI6:
	mov.n	a11, a2
	beqz.n	a2, .L72
	l32r	a3, .LC65
	movi	a4, 0x7f
	l32i.n	a6, a3, 0
	movi.n	a2, 0
	bltu	a4, a6, .L71
	l32r	a4, .LC66
	l32r	a10, .LC67
	l32i.n	a5, a4, 0
	movi.n	a12, 0x2c
	slli	a8, a5, 2
	add.n	a8, a8, a5
	slli	a8, a8, 1
	add.n	a8, a8, a5
	slli	a8, a8, 2
	addi.n	a5, a5, 1
	add.n	a10, a10, a8
	extui	a5, a5, 0, 7
	addi.n	a6, a6, 1
	call8	memcpy
	movi.n	a2, 1
	s32i.n	a5, a4, 0
	s32i.n	a6, a3, 0
	j	.L71
.L72:
.L71:
	retw.n
.LFE875:
	.size	offline_ringbuf_push, .-offline_ringbuf_push
	.literal_position
	.literal .LC68, _ZL7s_count
	.literal .LC69, _ZL15s_dropped_count
	.literal .LC70, _ZL6s_tail
	.literal .LC71, _ZL6s_head
	.literal .LC72, _ZL9s_ringbuf
	.align	4
	.global	offline_ringbuf_push_overwrite
	.type	offline_ringbuf_push_overwrite, @function
offline_ringbuf_push_overwrite:
.LFB876:
	entry	sp, 32
.LCFI7:
	beqz.n	a2, .L75
	l32r	a3, .LC68
	l32r	a5, .LC69
	l32i.n	a6, a3, 0
	movi	a4, 0x7f
	l32i.n	a7, a5, 0
	bltu	a4, a6, .L76
	addi.n	a6, a6, 1
	j	.L77
.L76:
	l32r	a8, .LC70
	addi.n	a7, a7, 1
	l32i.n	a4, a8, 0
	addi.n	a9, a6, -1
	addi.n	a4, a4, 1
	extui	a4, a4, 0, 7
	s32i.n	a4, a8, 0
	s32i.n	a7, a5, 0
	s32i.n	a9, a3, 0
.L77:
	l32r	a4, .LC71
	l32r	a9, .LC72
	l32i.n	a5, a4, 0
	movi.n	a12, 0x2c
	slli	a8, a5, 2
	add.n	a8, a8, a5
	slli	a8, a8, 1
	add.n	a8, a8, a5
	slli	a8, a8, 2
	add.n	a8, a9, a8
	mov.n	a11, a2
	mov.n	a10, a8
	call8	memcpy
	beqz.n	a7, .L78
	l8ui	a2, a10, 31
	movi.n	a7, 4
	or	a2, a2, a7
	s8i	a2, a10, 31
.L78:
	addi.n	a5, a5, 1
	extui	a5, a5, 0, 7
	s32i.n	a5, a4, 0
	s32i.n	a6, a3, 0
	movi.n	a2, 1
.L75:
	retw.n
.LFE876:
	.size	offline_ringbuf_push_overwrite, .-offline_ringbuf_push_overwrite
	.literal_position
	.literal .LC73, _ZL7s_count
	.literal .LC74, _ZL6s_tail
	.literal .LC75, _ZL9s_ringbuf
	.align	4
	.global	offline_ringbuf_pop
	.type	offline_ringbuf_pop, @function
offline_ringbuf_pop:
.LFB877:
	entry	sp, 32
.LCFI8:
	mov.n	a10, a2
	beqz.n	a2, .L85
	l32r	a3, .LC73
	movi.n	a2, 0
	l32i.n	a6, a3, 0
	beq	a6, a2, .L84
	l32r	a4, .LC74
	l32r	a11, .LC75
	l32i.n	a5, a4, 0
	movi.n	a12, 0x2c
	slli	a8, a5, 2
	add.n	a8, a8, a5
	slli	a8, a8, 1
	add.n	a8, a8, a5
	slli	a8, a8, 2
	addi.n	a5, a5, 1
	add.n	a11, a11, a8
	extui	a5, a5, 0, 7
	addi.n	a6, a6, -1
	call8	memcpy
	movi.n	a2, 1
	s32i.n	a5, a4, 0
	s32i.n	a6, a3, 0
	j	.L84
.L85:
.L84:
	retw.n
.LFE877:
	.size	offline_ringbuf_pop, .-offline_ringbuf_pop
	.literal_position
	.literal .LC76, _ZL7s_count
	.literal .LC77, _ZL9s_ringbuf
	.literal .LC78, _ZL6s_tail
	.align	4
	.global	offline_ringbuf_peek
	.type	offline_ringbuf_peek, @function
offline_ringbuf_peek:
.LFB878:
	entry	sp, 32
.LCFI9:
	mov.n	a10, a2
	beqz.n	a2, .L90
	l32r	a8, .LC76
	movi.n	a2, 0
	l32i.n	a8, a8, 0
	beq	a8, a2, .L89
	l32r	a2, .LC78
	movi.n	a12, 0x2c
	l32i.n	a11, a2, 0
	movi.n	a2, 1
	slli	a8, a11, 2
	add.n	a8, a8, a11
	slli	a8, a8, 1
	add.n	a8, a8, a11
	l32r	a11, .LC77
	slli	a8, a8, 2
	add.n	a11, a11, a8
	call8	memcpy
	j	.L89
.L90:
.L89:
	retw.n
.LFE878:
	.size	offline_ringbuf_peek, .-offline_ringbuf_peek
	.literal_position
	.literal .LC79, 1699999999
	.literal .LC80, _ZL7s_count
	.literal .LC81, _ZL6s_tail
	.literal .LC82, _ZL9s_ringbuf
	.literal .LC84, -1700000001
	.literal .LC85, -1700000000
	.align	4
	.global	offline_ringbuf_sync_clock
	.type	offline_ringbuf_sync_clock, @function
offline_ringbuf_sync_clock:
.LFB879:
	entry	sp, 48
.LCFI10:
	l32r	a5, .LC79
	bltu	a5, a2, .L93
	bgeu	a5, a3, .L93
	sub	a2, a3, a2
	movi.n	a4, 1
	bltu	a3, a2, .L97
	movi.n	a4, 0
.L97:
	l32r	a3, .LC80
	neg	a15, a4
	l32i.n	a11, a3, 0
	beqz.n	a11, .L93
	l32r	a3, .LC81
	l32r	a6, .LC82
	l32i.n	a3, a3, 0
	movi.n	a7, 1
	loop	a11, .L102_LEND
.L102:
	extui	a8, a3, 0, 7
	slli	a9, a8, 2
	add.n	a4, a9, a8
	slli	a4, a4, 1
	add.n	a4, a4, a8
	slli	a4, a4, 2
	add.n	a4, a6, a4
	l32i.n	a13, a4, 0
	l32r	a10, .LC85
	add.n	a4, a13, a2
	addi.n	a3, a3, 1
	add.n	a12, a4, a10
	bltu	a5, a13, .L98
	mov.n	a10, a7
	bltu	a4, a13, .L99
	movi.n	a10, 0
.L99:
	add.n	a10, a10, a15
	mov.n	a13, a7
	addi.n	a10, a10, -1
	bltu	a12, a4, .L100
	movi.n	a13, 0
.L100:
	add.n	a13, a13, a10
	bnez.n	a13, .L98
	add.n	a9, a9, a8
	slli	a9, a9, 1
	add.n	a8, a9, a8
	l32r	a14, .LC84
	slli	a8, a8, 2
	add.n	a8, a6, a8
	bltu	a14, a12, .L98
	l16ui	a9, a8, 40
	movi	a10, -0x81
	s32i.n	a4, a8, 0
	and	a4, a9, a10
	s16i	a4, a8, 40
.L98:
	nop.n
	.L102_LEND:
.L93:
	retw.n
.LFE879:
	.size	offline_ringbuf_sync_clock, .-offline_ringbuf_sync_clock
	.literal_position
	.literal .LC86, _ZL7s_count
	.align	4
	.global	offline_ringbuf_count
	.type	offline_ringbuf_count, @function
offline_ringbuf_count:
.LFB880:
	entry	sp, 32
.LCFI11:
	l32r	a8, .LC86
	l32i.n	a2, a8, 0
	retw.n
.LFE880:
	.size	offline_ringbuf_count, .-offline_ringbuf_count
	.align	4
	.global	offline_ringbuf_capacity
	.type	offline_ringbuf_capacity, @function
offline_ringbuf_capacity:
.LFB881:
	entry	sp, 32
.LCFI12:
	movi	a2, 0x80
	retw.n
.LFE881:
	.size	offline_ringbuf_capacity, .-offline_ringbuf_capacity
	.literal_position
	.literal .LC87, _ZL7s_count
	.align	4
	.global	offline_ringbuf_is_empty
	.type	offline_ringbuf_is_empty, @function
offline_ringbuf_is_empty:
.LFB882:
	entry	sp, 32
.LCFI13:
	l32r	a2, .LC87
	movi.n	a9, 1
	l32i.n	a2, a2, 0
	movi.n	a8, 0
	moveqz	a8, a9, a2
	mov.n	a2, a8
	retw.n
.LFE882:
	.size	offline_ringbuf_is_empty, .-offline_ringbuf_is_empty
	.literal_position
	.literal .LC88, _ZL7s_count
	.align	4
	.global	offline_ringbuf_is_full
	.type	offline_ringbuf_is_full, @function
offline_ringbuf_is_full:
.LFB883:
	entry	sp, 32
.LCFI14:
	l32r	a2, .LC88
	movi	a9, 0x7f
	l32i.n	a8, a2, 0
	movi.n	a2, 1
	bltu	a9, a8, .L114
	movi.n	a2, 0
.L114:
	extui	a2, a2, 0, 1
	retw.n
.LFE883:
	.size	offline_ringbuf_is_full, .-offline_ringbuf_is_full
	.literal_position
	.literal .LC89, _ZL6s_head
	.literal .LC90, _ZL6s_tail
	.literal .LC91, _ZL7s_count
	.literal .LC92, _ZL15s_dropped_count
	.align	4
	.global	offline_ringbuf_clear
	.type	offline_ringbuf_clear, @function
offline_ringbuf_clear:
.LFB884:
	entry	sp, 32
.LCFI15:
	l32r	a9, .LC89
	movi.n	a8, 0
	s32i.n	a8, a9, 0
	l32r	a9, .LC90
	s32i.n	a8, a9, 0
	l32r	a9, .LC91
	s32i.n	a8, a9, 0
	l32r	a9, .LC92
	s32i.n	a8, a9, 0
	retw.n
.LFE884:
	.size	offline_ringbuf_clear, .-offline_ringbuf_clear
	.literal_position
	.literal .LC93, _ZL15s_dropped_count
	.align	4
	.global	offline_ringbuf_dropped_count
	.type	offline_ringbuf_dropped_count, @function
offline_ringbuf_dropped_count:
.LFB885:
	entry	sp, 32
.LCFI16:
	l32r	a8, .LC93
	l32i.n	a2, a8, 0
	retw.n
.LFE885:
	.size	offline_ringbuf_dropped_count, .-offline_ringbuf_dropped_count
	.literal_position
	.literal .LC94, _ZL15s_dropped_count
	.align	4
	.global	offline_ringbuf_reset_dropped
	.type	offline_ringbuf_reset_dropped, @function
offline_ringbuf_reset_dropped:
.LFB886:
	entry	sp, 32
.LCFI17:
	l32r	a8, .LC94
	movi.n	a9, 0
	s32i.n	a9, a8, 0
	retw.n
.LFE886:
	.size	offline_ringbuf_reset_dropped, .-offline_ringbuf_reset_dropped
	.section	.text.startup,"ax",@progbits
	.literal_position
	.literal .LC95, _ZL9s_ringbuf+32
	.literal .LC98, 0x7fc00000
	.align	4
	.type	_GLOBAL__sub_I_tinyml_compute_vn_aqi, @function
_GLOBAL__sub_I_tinyml_compute_vn_aqi:
.LFB1002:
	entry	sp, 32
.LCFI18:
	l32r	a8, .LC95
	l32r	a11, .LC98
	movi.n	a10, 0
	movi.n	a12, 1
	movi	a9, 0x80
	loop	a9, .L119_LEND
.L119:
	s32i.n	a11, a8, 0
	s32i.n	a11, a8, 4
	s16i	a10, a8, 8
	s8i	a10, a8, 10
	s8i	a12, a8, 11
	addi	a8, a8, 44
	.L119_LEND:
	retw.n
.LFE1002:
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
	.4byte	.LFB871
	.4byte	.LFE871-.LFB871
	.byte	0x4
	.4byte	.LCFI5-.LFB871
	.byte	0xe
	.uleb128 0x320
	.align	4
.LEFDE1:
	.ident	"GCC: (crosstool-NG esp-2021r2-patch5) 8.4.0"
