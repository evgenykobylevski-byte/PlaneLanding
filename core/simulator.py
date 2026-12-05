from __future__ import annotations

from .params import SimulationParams
from . import aerodynamics, engine, chassis, lateral_control

G_KGS_TO_N = 9.80665
G0 = 9.81
KMH_TO_MPS = 1000 / 3600


def _low_speed_brake_factor(speed_kmh: float, params: SimulationParams) -> float:
    """Коэффициент плавного ослабления тормозов на малой скорости."""
    if not params.brake_low_speed_taper_enabled:
        return 1.0

    start = float(params.brake_low_speed_taper_start_kmh)
    end = float(params.brake_low_speed_taper_end_kmh)
    power = max(0.1, float(params.brake_low_speed_taper_power))

    if start <= end:
        return 1.0
    if speed_kmh >= start:
        return 1.0
    if speed_kmh <= end:
        return 0.0

    x = (speed_kmh - end) / (start - end)
    return max(0.0, min(1.0, x ** power))


def _nose_share_percent(nose_kgs: float, left_kgs: float, right_kgs: float) -> float:
    """Доля нагрузки, приходящаяся на носовую стойку, в процентах."""
    total = nose_kgs + left_kgs + right_kgs
    return 100.0 * nose_kgs / total if total > 0.0 else 0.0


def _apply_lateral_load_transfer(
    *,
    main_total_load_n: float,
    wind_side_force_n: float,
    params: SimulationParams,
) -> tuple[float, float, float]:
    """Перераспределить нагрузку основных стоек от кренящего момента бокового ветра.

    Для момента берётся только сила ветра, приложенная выше ВПП: реакции шин в неё
    не входят. При ветре слева разгружается левая стойка, при ветре справа — правая.
    """
    if (not params.lateral_load_transfer_enabled) or main_total_load_n <= 0.0 or params.gear_half_track_m <= 0.0:
        return 0.5 * main_total_load_n, 0.5 * main_total_load_n, 0.0

    cg_height_m = chassis.get_cg_height_by_mass(params.plane_mass_kg, params)
    transfer_each_n = wind_side_force_n * cg_height_m / (2.0 * params.gear_half_track_m)
    max_delta_n = 0.5 * main_total_load_n
    transfer_each_n = max(-max_delta_n, min(max_delta_n, transfer_each_n))

    left = 0.5 * main_total_load_n - transfer_each_n
    right = 0.5 * main_total_load_n + transfer_each_n
    return left, right, transfer_each_n


def _gear_state(
    nose_touching: bool,
    is_static_stop: bool = False,
    normal_total_kgs: float | None = None,
) -> tuple[int, str]:
    """Вернуть состояние контакта шасси по фактическим нормальным реакциям.

    Нулевая реакция важнее плановой фазы: при подъёмной силе выше веса стойки
    геометрически выбраны, но не нагружены.
    """
    if normal_total_kgs is not None and normal_total_kgs <= 1e-3:
        return 0, "нет реакции стоек"
    if is_static_stop:
        return 3, "остановка, три стойки"
    if nose_touching:
        return 2, "три стойки"
    return 1, "основные стойки"


def _chute_state(time_s: float, nose_touch_time: float | None, chute_cd: float, params: SimulationParams) -> tuple[int, str]:
    """Вернуть код и текстовое состояние тормозного парашюта на текущем шаге."""
    if not params.plane_has_brake_chute:
        return 0, "нет"
    if nose_touch_time is None:
        return 0, "не выпущен"
    delay = max(0.0, params.chute_deploy_delay_after_nose_touch_s)
    if time_s < nose_touch_time + delay:
        return 1, "задержка"
    if chute_cd > 0.0:
        return 2, "раскрыт"
    return 1, "ожидание"


def compute_ground_roll(params: SimulationParams) -> tuple[float, dict[str, list]]:
    """Явный Эйлер от касания до остановки. Возвращает путь (м) и словарь рядов для таблицы и графиков."""
    params.validate()

    dt = params.time_step_s
    time_s = 0.0
    speed = params.plane_touchdown_speed_mps
    distance = 0.0
    nose_touch_time = None

    current_brake_pedal_left = 0.0
    current_brake_pedal_right = 0.0
    brakes_armed = False
    lateral_state = lateral_control.LateralState()
    lateral_result = None

    load_transfer_iterations = max(1, int(params.load_transfer_iterations))
    brake_moment_enabled = bool(params.brake_moment_transfer_enabled)

    series: dict[str, list] = {
        "time": [],
        "speed_kmh": [],
        "airspeed_kmh": [],
        "speed": [],
        "distance": [],
        "accel": [],
        "nx": [],
        "alpha": [],
        "mu": [],
        "brake_pedal": [],
        "brake_pedal_left": [],
        "brake_pedal_right": [],
        "brake_effective_left": [],
        "brake_effective_right": [],
        "brake_low_speed_factor": [],
        "lift_kgs": [],
        "weight_kgs": [],
        "normal_total_kgs": [],
        "lift_minus_weight_kgs": [],
        "contact_state": [],
        "plane_cd": [],
        "chute_cd": [],
        "total_cd": [],
        "total_aero_drag_kgs": [],
        "engine_thrust_x_kgs": [],
        "total_brake_kgs": [],
        "wheel_brake_kgs": [],
        "rolling_force_kgs": [],
        "nose_rolling_friction_kgs": [],
        "brake_force_left_kgs": [],
        "brake_force_right_kgs": [],
        "brake_force_nose_kgs": [],
        "nose_load_kgs": [],
        "left_main_load_kgs": [],
        "right_main_load_kgs": [],
        "main_total_load_kgs": [],
        "nose_load_percent": [],
        "aero_moment_nm": [],
        "thrust_moment_nm": [],
        "load_transfer_moment_nm": [],
        "longitudinal_ground_force_kgs": [],
        "is_static_stop": [],

        # Расширенный вывод для сопоставления расчётных параметров.
        "M": [],                  # число Маха
        "Q": [],                  # скоростной напор, Па
        "Q_kgf_m2": [],           # скоростной напор, кгс/м²
        "DS": [],                 # приращение пути за шаг, м
        "Xt": [],                 # продольная составляющая тяги, кгс
        "shassi_code": [],
        "shassi_state": [],
        "chute_state_code": [],
        "chute_state": [],

        # Геометрия, продублированная в ряд для таблиц и экспорта.
        "X_CG": [],
        "X_MAC_LE": [],
        "MAC_LENGTH": [],
        "CG_PERCENT_MAC": [],
        "X_NOSE_CONTACT": [],
        "X_MAIN_CONTACT": [],
        "X_NOSE_ARM": [],
        "X_MAIN_ARM": [],
        "Z_CG_UNCOMPRESSED": [],
        "Z_THRUST_AXIS_UNCOMPRESSED": [],
        "H_THRUST": [],

        # Боковое движение и путевое управление
        "Y": [],
        "Vy_lateral": [],
        "Beta": [],
        "Beta_raw": [],
        "Beta_used": [],
        "Beta_valid": [],
        "Kurs": [],
        "Wz": [],
        "Nz": [],
        "rudder_cmd_deg": [],
        "rudder_target_deg": [],
        "nose_wheel_cmd_deg": [],
        "nose_wheel_target_deg": [],
        "rudder_authority": [],
        "nose_wheel_authority": [],
        "crosswind_force_kgs": [],
        "vtail_force_kgs": [],
        "rudder_force_kgs": [],
        "nose_wheel_force_kgs": [],
        "main_lateral_force_kgs": [],
        "total_side_force_kgs": [],
        "yaw_moment_vtail_nm": [],
        "yaw_moment_nose_wheel_nm": [],
        "yaw_moment_diff_brake_nm": [],
        "yaw_moment_diff_thrust_nm": [],
        "yaw_damping_moment_nm": [],
        "total_yaw_moment_nm": [],
        "Pdv_l": [],
        "Pdv_r": [],
        "main_tire_lateral_reserve": [],
        "nose_tire_lateral_reserve": [],
        "lateral_load_transfer_kgs": [],
        "crosswind_mps": [],
        "crosswind_from_text": [],
        "VTAIL_ARM": [],
        "VTAIL_AREA": [],
        "RUDDER_AREA": [],
    }

    def append_row(
        *, speed_value: float, airspeed_value: float, speed_kmh: float,
        airspeed_kmh: float, mach: float, dynamic_pressure_pa: float,
        delta_distance_m: float, alpha_deg: float, accel: float, nx: float,
        braking_mu: float, brake_factor: float, brake_pedal_left: float,
        brake_pedal_right: float, effective_pedal_left: float,
        effective_pedal_right: float, lift_n: float, plane_cd: float,
        chute_cd: float, total_cd: float, total_aero_drag_n: float,
        thrust_x_n: float, total_brake_n: float, wheel_brake_n: float,
        rolling_force_n: float, nose_rolling_friction_n: float,
        brake_force_left_n: float, brake_force_right_n: float,
        nose_load_n: float, main_total_load_n: float, left_main_load_n: float,
        right_main_load_n: float, aero_moment_nm: float, thrust_moment_nm: float,
        load_transfer_moment_nm: float, longitudinal_ground_force_n: float,
        nose_touching: bool, lateral: lateral_control.LateralStepResult | None = None,
        start: lateral_control.LateralStepResult | None = None,
        lateral_load_transfer_n: float = 0.0,
        is_static_stop: bool = False,
    ) -> None:
        """Добавить текущий расчётный шаг во все ряды, переводя выводимые силы в кгс."""
        lift_kgs = lift_n / G_KGS_TO_N
        total_aero_drag_kgs = total_aero_drag_n / G_KGS_TO_N
        total_brake_kgs = total_brake_n / G_KGS_TO_N
        wheel_brake_kgs = wheel_brake_n / G_KGS_TO_N
        rolling_force_kgs = rolling_force_n / G_KGS_TO_N
        nose_rolling_friction_kgs = nose_rolling_friction_n / G_KGS_TO_N
        brake_force_left_kgs = brake_force_left_n / G_KGS_TO_N
        brake_force_right_kgs = brake_force_right_n / G_KGS_TO_N
        nose_load_kgs = nose_load_n / G_KGS_TO_N
        left_main_kgs = left_main_load_n / G_KGS_TO_N
        right_main_kgs = right_main_load_n / G_KGS_TO_N
        main_total_load_kgs = main_total_load_n / G_KGS_TO_N
        weight_kgs = params.plane_mass_kg * G0 / G_KGS_TO_N
        normal_total_kgs = nose_load_kgs + left_main_kgs + right_main_kgs
        lift_minus_weight_kgs = lift_kgs - weight_kgs
        if normal_total_kgs <= 1e-3:
            contact_state = "нет реакции"
        elif normal_total_kgs < 0.05 * weight_kgs:
            contact_state = "сильно разгружено"
        else:
            contact_state = "контакт"
        gear_code, gear_text = _gear_state(nose_touching, is_static_stop, normal_total_kgs)
        nose_percent = _nose_share_percent(nose_load_kgs, left_main_kgs, right_main_kgs)
        longitudinal_ground_force_kgs = longitudinal_ground_force_n / G_KGS_TO_N
        thrust_x_kgs = thrust_x_n / G_KGS_TO_N
        chute_code, chute_text = _chute_state(time_s, nose_touch_time, chute_cd, params)

        series["time"].append(time_s)
        series["speed_kmh"].append(speed_kmh)
        series["airspeed_kmh"].append(airspeed_kmh)
        series["speed"].append(speed_value)
        series["distance"].append(distance)
        series["accel"].append(accel)
        series["nx"].append(nx)
        series["alpha"].append(alpha_deg)
        series["mu"].append(braking_mu)
        series["brake_pedal"].append(0.5 * (brake_pedal_left + brake_pedal_right))
        series["brake_pedal_left"].append(brake_pedal_left)
        series["brake_pedal_right"].append(brake_pedal_right)
        series["brake_effective_left"].append(effective_pedal_left)
        series["brake_effective_right"].append(effective_pedal_right)
        series["brake_low_speed_factor"].append(brake_factor)
        series["lift_kgs"].append(lift_kgs)
        series["weight_kgs"].append(weight_kgs)
        series["normal_total_kgs"].append(normal_total_kgs)
        series["lift_minus_weight_kgs"].append(lift_minus_weight_kgs)
        series["contact_state"].append(contact_state)
        series["plane_cd"].append(plane_cd)
        series["chute_cd"].append(chute_cd)
        series["total_cd"].append(total_cd)
        series["total_aero_drag_kgs"].append(total_aero_drag_kgs)
        series["engine_thrust_x_kgs"].append(thrust_x_kgs)
        series["total_brake_kgs"].append(total_brake_kgs)
        series["wheel_brake_kgs"].append(wheel_brake_kgs)
        series["rolling_force_kgs"].append(rolling_force_kgs)
        series["nose_rolling_friction_kgs"].append(nose_rolling_friction_kgs)
        series["brake_force_left_kgs"].append(brake_force_left_kgs)
        series["brake_force_right_kgs"].append(brake_force_right_kgs)
        series["brake_force_nose_kgs"].append(nose_rolling_friction_kgs)
        series["nose_load_kgs"].append(nose_load_kgs)
        series["left_main_load_kgs"].append(left_main_kgs)
        series["right_main_load_kgs"].append(right_main_kgs)
        series["main_total_load_kgs"].append(main_total_load_kgs)
        series["nose_load_percent"].append(nose_percent)
        series["aero_moment_nm"].append(aero_moment_nm)
        series["thrust_moment_nm"].append(thrust_moment_nm)
        series["load_transfer_moment_nm"].append(load_transfer_moment_nm)
        series["longitudinal_ground_force_kgs"].append(longitudinal_ground_force_kgs)
        series["is_static_stop"].append(bool(is_static_stop))

        series["M"].append(mach)
        series["Q"].append(dynamic_pressure_pa)
        series["Q_kgf_m2"].append(dynamic_pressure_pa / G_KGS_TO_N)
        series["DS"].append(delta_distance_m)
        series["Xt"].append(thrust_x_kgs)
        series["shassi_code"].append(gear_code)
        series["shassi_state"].append(gear_text)
        series["chute_state_code"].append(chute_code)
        series["chute_state"].append(chute_text)

        series["X_CG"].append(params.x_cg_m)
        series["X_MAC_LE"].append(params.x_mac_le_m)
        series["MAC_LENGTH"].append(params.mac_length_m)
        series["CG_PERCENT_MAC"].append(params.cg_percent_mac)
        series["X_NOSE_CONTACT"].append(params.x_nose_contact_m)
        series["X_MAIN_CONTACT"].append(params.x_main_contact_m)
        series["X_NOSE_ARM"].append(params.x_nose_gear_m)
        series["X_MAIN_ARM"].append(params.x_main_gear_m)
        series["Z_CG_UNCOMPRESSED"].append(params.z_mac_uncompressed_m)
        series["Z_THRUST_AXIS_UNCOMPRESSED"].append(params.z_thrust_axis_uncompressed_m)
        series["H_THRUST"].append(params.h_thrust_m)

        if lateral is None:
            lateral_values = {
                "Y": 0.0, "Vy_lateral": 0.0, "Beta": 0.0, "Beta_raw": 0.0, "Beta_used": 0.0, "Beta_valid": False,
                "Kurs": 0.0, "Wz": 0.0, "Nz": 0.0,
                "rudder_cmd_deg": 0.0, "rudder_target_deg": 0.0,
                "nose_wheel_cmd_deg": 0.0, "nose_wheel_target_deg": 0.0,
                "rudder_authority": 0.0, "nose_wheel_authority": 0.0,
                "crosswind_force_kgs": 0.0, "vtail_force_kgs": 0.0, "rudder_force_kgs": 0.0,
                "nose_wheel_force_kgs": 0.0, "main_lateral_force_kgs": 0.0, "total_side_force_kgs": 0.0,
                "yaw_moment_vtail_nm": 0.0, "yaw_moment_nose_wheel_nm": 0.0,
                "yaw_moment_diff_brake_nm": 0.0, "yaw_moment_diff_thrust_nm": 0.0,
                "yaw_damping_moment_nm": 0.0,
                "total_yaw_moment_nm": 0.0, "Pdv_l": 0.0, "Pdv_r": 0.0,
                "main_tire_lateral_reserve": 1.0, "nose_tire_lateral_reserve": 1.0,
                "lateral_load_transfer_kgs": 0.0,
                "crosswind_mps": lateral_control.get_crosswind_component_mps(params),
                "crosswind_from_text": lateral_control.describe_crosswind(params),
            }
        else:
            lateral_values = {
                "Y": start.y_m if start else 0.0,
                "Vy_lateral": start.vy_mps if start else 0.0,
                "Beta": lateral.beta_deg,
                "Beta_raw": lateral.beta_raw_deg,
                "Beta_used": lateral.beta_used_deg,
                "Beta_valid": lateral.beta_valid,
                "Kurs": start.heading_deg if start else 0.0,
                "Wz": start.yaw_rate_deg_s if start else 0.0,
                "Nz": lateral.nz,
                "rudder_cmd_deg": lateral.rudder_cmd_deg,
                "rudder_target_deg": lateral.rudder_target_deg,
                "nose_wheel_cmd_deg": lateral.nose_wheel_cmd_deg,
                "nose_wheel_target_deg": lateral.nose_wheel_target_deg,
                "rudder_authority": lateral.rudder_authority,
                "nose_wheel_authority": lateral.nose_wheel_authority,
                "crosswind_force_kgs": lateral.crosswind_force_n / G_KGS_TO_N,
                "vtail_force_kgs": lateral.vtail_force_n / G_KGS_TO_N,
                "rudder_force_kgs": lateral.rudder_force_n / G_KGS_TO_N,
                "nose_wheel_force_kgs": lateral.nose_wheel_force_n / G_KGS_TO_N,
                "main_lateral_force_kgs": lateral.main_lateral_force_n / G_KGS_TO_N,
                "total_side_force_kgs": lateral.total_side_force_n / G_KGS_TO_N,
                "yaw_moment_vtail_nm": lateral.yaw_moment_vtail_nm,
                "yaw_moment_nose_wheel_nm": lateral.yaw_moment_nose_wheel_nm,
                "yaw_moment_diff_brake_nm": lateral.yaw_moment_diff_brake_nm,
                "yaw_moment_diff_thrust_nm": lateral.yaw_moment_diff_thrust_nm,
                "yaw_damping_moment_nm": lateral.yaw_damping_moment_nm,
                "total_yaw_moment_nm": lateral.total_yaw_moment_nm,
                "Pdv_l": lateral.thrust_left_n / G_KGS_TO_N,
                "Pdv_r": lateral.thrust_right_n / G_KGS_TO_N,
                "main_tire_lateral_reserve": lateral.main_tire_lateral_reserve,
                "nose_tire_lateral_reserve": lateral.nose_tire_lateral_reserve,
                "lateral_load_transfer_kgs": lateral_load_transfer_n / G_KGS_TO_N,
                "crosswind_mps": lateral.crosswind_mps,
                "crosswind_from_text": lateral.crosswind_from_text,
            }

        if is_static_stop and start is not None:
            # Условная статика сохраняет положение, но не динамику последнего шага.
            lateral_values.update(Y=start.y_m, Kurs=start.heading_deg)

        for key, value in lateral_values.items():
            series[key].append(value)
        series["VTAIL_ARM"].append(params.vtail_arm_m)
        series["VTAIL_AREA"].append(params.vtail_area_m2)
        series["RUDDER_AREA"].append(params.rudder_area_m2)

    while speed > params.min_stop_speed_mps:
        airspeed = max(0.0, speed + params.env_headwind_mps)
        speed_kmh = speed / KMH_TO_MPS
        airspeed_kmh = airspeed / KMH_TO_MPS
        mach = airspeed / params.env_speed_of_sound if params.env_speed_of_sound > 0.0 else 0.0
        dynamic_pressure_pa = 0.5 * params.env_air_density * airspeed * airspeed



        # Тангаж задаётся законом α(t): либо плавный переход, либо выдерживание
        # посадочного угла до касания носовой стойки.
        alpha_deg = aerodynamics.get_alpha_deg(time_s, params)
        
        nose_touching = time_s >= params.nose_gear_touch_time_s
        if nose_touching and nose_touch_time is None:
            nose_touch_time = time_s

        cl, plane_cd = aerodynamics.get_aero_coeffs(alpha_deg, params)
        chute_cd = aerodynamics.get_effective_chute_cd(time_s, nose_touch_time, params)
        total_cd = plane_cd + chute_cd

        lift_n = aerodynamics.compute_lift(params.env_air_density, params.plane_wing_area, airspeed, cl)



        total_aero_drag_n = aerodynamics.compute_drag(params.env_air_density, params.plane_wing_area, airspeed, total_cd)
        aero_moment_nm = aerodynamics.compute_aero_moment(params.env_air_density, airspeed, params.plane_wing_area, params)

        thrust_n_raw = engine.compute_engine_thrust(mach, params)
        engine_total_factor = 0.5 * (max(0.0, params.left_engine_thrust_factor) + max(0.0, params.right_engine_thrust_factor))
        thrust_n = thrust_n_raw * engine_total_factor
        thrust_x_n, thrust_y_n = engine.get_thrust_components(thrust_n, alpha_deg, params)
        thrust_moment_nm = thrust_x_n * params.h_thrust_m

        # Подъёмная сила используется как есть, без искусственного ограничения.
        total_normal_force_n = max(0.0, params.plane_mass_kg * G0 - lift_n - thrust_y_n)

        speed_mps_threshold_roll = params.rolling_speed_kmh * KMH_TO_MPS
        speed_mps_threshold_main = params.main_brake_speed_kmh * KMH_TO_MPS
        rolling_mu = chassis.get_rolling_mu(params)

        if nose_touching and speed <= speed_mps_threshold_roll:
            braking_mu = chassis.get_braking_mu(speed, params)
        else:
            braking_mu = rolling_mu

        if nose_touching and speed <= speed_mps_threshold_main:
            brakes_armed = True

        base_pedal = 1.0 if brakes_armed else 0.0
        target_left, target_right = chassis.apply_brake_asymmetry(base_pedal, params.brake_asymmetry)
        max_brake_change = params.brake_pedal_rate_per_second * dt
        current_brake_pedal_left = chassis.smooth_brake_pedal(target_left, current_brake_pedal_left, max_brake_change)
        current_brake_pedal_right = chassis.smooth_brake_pedal(target_right, current_brake_pedal_right, max_brake_change)

        brake_factor = _low_speed_brake_factor(speed_kmh, params) if nose_touching else 0.0
        effective_pedal_left = current_brake_pedal_left * brake_factor
        effective_pedal_right = current_brake_pedal_right * brake_factor

        longitudinal_ground_force_n = 0.0
        nose_load_n = main_total_load_n = left_main_load_n = right_main_load_n = 0.0
        brake_force_left_n = brake_force_right_n = 0.0
        nose_rolling_friction_n = left_rolling_friction_n = right_rolling_friction_n = 0.0
        rolling_force_n = 0.0

        if nose_touching:
            for _ in range(load_transfer_iterations if brake_moment_enabled else 1):
                force_for_moment_n = longitudinal_ground_force_n if brake_moment_enabled else 0.0
                nose_load_n, main_total_load_n, left_main_load_n, right_main_load_n = chassis.compute_post_nose_touch_loads(
                    total_normal_force_n, force_for_moment_n, aero_moment_nm, thrust_x_n, params.plane_mass_kg, params
                )
                brake_force_left_n, brake_force_right_n = chassis.compute_brake_force(
                    braking_mu, left_main_load_n, right_main_load_n, effective_pedal_left, effective_pedal_right
                )
                nose_rolling_friction_n = rolling_mu * nose_load_n
                left_rolling_friction_n = rolling_mu * left_main_load_n
                right_rolling_friction_n = rolling_mu * right_main_load_n
                rolling_force_n = nose_rolling_friction_n + left_rolling_friction_n + right_rolling_friction_n
                longitudinal_ground_force_n = brake_force_left_n + brake_force_right_n + rolling_force_n
        else:
            nose_load_n, main_total_load_n, left_main_load_n, right_main_load_n = chassis.compute_pre_nose_touch_loads(total_normal_force_n)
            left_rolling_friction_n = rolling_mu * left_main_load_n
            right_rolling_friction_n = rolling_mu * right_main_load_n
            rolling_force_n = left_rolling_friction_n + right_rolling_friction_n
            longitudinal_ground_force_n = rolling_force_n

        load_transfer_moment_nm = (
            max(0.0, longitudinal_ground_force_n) * chassis.get_cg_height_by_mass(params.plane_mass_kg, params)
            if nose_touching and brake_moment_enabled else 0.0
        )

        # Силы относятся к текущему шагу, новые координаты — к следующей строке.
        start = lateral_result
        lateral_result = lateral_control.compute_lateral_step(
            lateral_state,
            params=params,
            dt=dt,
            speed_mps=speed,
            dynamic_pressure_pa=dynamic_pressure_pa,
            nose_touching=nose_touching,
            nose_load_n=nose_load_n,
            main_total_load_n=main_total_load_n,
            brake_force_left_n=brake_force_left_n,
            brake_force_right_n=brake_force_right_n,
            engine_thrust_total_n=thrust_n,
            longitudinal_mu=braking_mu,
        )

        lateral_load_transfer_n = 0.0
        if lateral_result is not None and nose_touching:
            left_main_load_n, right_main_load_n, lateral_load_transfer_n = _apply_lateral_load_transfer(
                main_total_load_n=main_total_load_n,
                wind_side_force_n=lateral_result.crosswind_force_n,
                params=params,
            )

        wheel_brake_n = longitudinal_ground_force_n
        total_brake_n = wheel_brake_n + total_aero_drag_n - thrust_x_n
        accel = -total_brake_n / params.plane_mass_kg
        nx = accel / G0

        new_speed = max(0.0, speed + accel * dt)
        avg_speed = 0.5 * (speed + new_speed)
        delta_distance_m = avg_speed * dt

        append_row(
            speed_value=speed, airspeed_value=airspeed, speed_kmh=speed_kmh, airspeed_kmh=airspeed_kmh,
            mach=mach, dynamic_pressure_pa=dynamic_pressure_pa, delta_distance_m=delta_distance_m,
            alpha_deg=alpha_deg, accel=accel, nx=nx, braking_mu=braking_mu, brake_factor=brake_factor,
            brake_pedal_left=current_brake_pedal_left, brake_pedal_right=current_brake_pedal_right,
            effective_pedal_left=effective_pedal_left, effective_pedal_right=effective_pedal_right,
            lift_n=lift_n,
            plane_cd=plane_cd, chute_cd=chute_cd, total_cd=total_cd,
            total_aero_drag_n=total_aero_drag_n, thrust_x_n=thrust_x_n,
            total_brake_n=total_brake_n, wheel_brake_n=wheel_brake_n, rolling_force_n=rolling_force_n,
            nose_rolling_friction_n=nose_rolling_friction_n, brake_force_left_n=brake_force_left_n,
            brake_force_right_n=brake_force_right_n, nose_load_n=nose_load_n,
            main_total_load_n=main_total_load_n, left_main_load_n=left_main_load_n,
            right_main_load_n=right_main_load_n, aero_moment_nm=aero_moment_nm,
            thrust_moment_nm=thrust_moment_nm, load_transfer_moment_nm=load_transfer_moment_nm,
            longitudinal_ground_force_n=longitudinal_ground_force_n,
            nose_touching=nose_touching,
            lateral=lateral_result, start=start,
            lateral_load_transfer_n=lateral_load_transfer_n,
        )

        distance += delta_distance_m
        speed = new_speed
        time_s += dt

    if params.final_static_stop_point_enabled:
        total_normal_force_n = params.plane_mass_kg * G0
        nose_load_n, main_total_load_n, left_main_load_n, right_main_load_n = chassis.compute_post_nose_touch_loads(
            total_normal_force_n, 0.0, 0.0, 0.0, params.plane_mass_kg, params
        )
        alpha_deg = aerodynamics.get_alpha_deg(time_s, params)
        cl, plane_cd = aerodynamics.get_aero_coeffs(alpha_deg, params)
        chute_cd = aerodynamics.get_effective_chute_cd(time_s, nose_touch_time, params)
        total_cd = plane_cd + chute_cd
        append_row(
            speed_value=0.0, airspeed_value=0.0, speed_kmh=0.0, airspeed_kmh=0.0,
            mach=0.0, dynamic_pressure_pa=0.0, delta_distance_m=0.0,
            alpha_deg=alpha_deg, accel=0.0, nx=0.0,
            braking_mu=chassis.get_braking_mu(0.0, params), brake_factor=0.0,
            brake_pedal_left=current_brake_pedal_left, brake_pedal_right=current_brake_pedal_right,
            effective_pedal_left=0.0, effective_pedal_right=0.0,
            lift_n=0.0,
            plane_cd=plane_cd, chute_cd=chute_cd, total_cd=total_cd,
            total_aero_drag_n=0.0, thrust_x_n=0.0, total_brake_n=0.0,
            wheel_brake_n=0.0, rolling_force_n=0.0, nose_rolling_friction_n=0.0,
            brake_force_left_n=0.0, brake_force_right_n=0.0, nose_load_n=nose_load_n,
            main_total_load_n=main_total_load_n, left_main_load_n=left_main_load_n,
            right_main_load_n=right_main_load_n, aero_moment_nm=0.0, thrust_moment_nm=0.0,
            load_transfer_moment_nm=0.0, longitudinal_ground_force_n=0.0,
            nose_touching=True, start=lateral_result, is_static_stop=True,
        )

    return distance, series
