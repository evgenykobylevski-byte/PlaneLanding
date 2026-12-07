from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

FieldType = Literal["float", "int", "bool", "list", "choice"]


@dataclass(frozen=True)
class InputField:
    group: str
    attr: str
    label: str
    field_type: FieldType
    choices: tuple[str, ...] = ()
    # Внутренние значения для русифицированных списков. Если не заданы,
    # отображаемое и внутреннее значения совпадают.
    choice_values: tuple[str, ...] = ()
    # Множитель отображения: хранимое значение (СИ, м/с) × display_factor = показанное.
    # Для скоростей в км/ч это 3.6 (поле показывает км/ч, а в модель пишутся м/с).
    display_factor: float = 1.0


FIELDS: list[InputField] = [
    # Самолёт
    InputField("Самолёт", "plane_mass_kg", "Масса, кг", "float"),
    InputField("Самолёт", "plane_max_landing_mass_kg", "Верхняя опорная масса для высоты ЦМ, кг", "float"),
    InputField("Самолёт", "plane_wing_area", "Площадь крыла S, м²", "float"),
    InputField("Самолёт", "plane_touchdown_speed_mps", "Скорость касания, км/ч", "float", display_factor=3.6),
    InputField("Самолёт", "auto_touchdown_speed", "Скорость касания — авто (от α и веса)", "bool"),
    InputField("Самолёт", "touchdown_speed_factor", "Коэффициент скорости касания (1,0: Yₐ = G)", "float"),

    # Центровка и геометрия
    InputField("Центровка и геометрия", "use_absolute_geometry", "Считать плечи из координат", "bool"),
    InputField("Центровка и геометрия", "x_cg_m", "X Ц.М. от носа, м", "float"),
    InputField("Центровка и геометрия", "x_mac_le_m", "X начала САХ от носа, м", "float"),
    InputField("Центровка и геометрия", "mac_length_m", "Длина САХ, м", "float"),
    InputField("Центровка и геометрия", "cg_percent_mac", "Центровка, % САХ", "float"),
    InputField("Центровка и геометрия", "x_nose_contact_m", "X касания носовой опоры от носа, м", "float"),
    InputField("Центровка и геометрия", "x_main_contact_m", "X касания основных опор от носа, м", "float"),
    InputField("Центровка и геометрия", "z_mac_uncompressed_m", "Z САХ от ВПП без обжатия, м", "float"),
    InputField("Центровка и геометрия", "z_thrust_axis_uncompressed_m", "Z оси сопла от ВПП без обжатия, м", "float"),
    InputField("Центровка и геометрия", "gear_full_compression_m", "Полное обжатие стоек, м", "float"),
    InputField("Центровка и геометрия", "x_nose_gear_m", "Плечо Ц.М. → носовая опора, м", "float"),
    InputField("Центровка и геометрия", "x_main_gear_m", "Плечо Ц.М. → основные опоры, м", "float"),
    InputField("Центровка и геометрия", "gear_half_track_m", "Полуколея основных стоек, м", "float"),
    InputField("Центровка и геометрия", "cg_height_max_m", "Высота Ц.М. без обжатия, м", "float"),
    InputField("Центровка и геометрия", "cg_height_min_m", "Высота Ц.М. при полном обжатии, м", "float"),
    InputField("Центровка и геометрия", "ba_m", "САХ bₐ, м", "float"),
    InputField("Центровка и геометрия", "h_thrust_m", "Вертикальное плечо тяги hₚ, м", "float"),
    InputField("Центровка и геометрия", "mz_coeff", "Коэффициент продольного момента m_z", "float"),

    # Среда и покрытие
    InputField("Среда и ВПП", "env_headwind_mps", "Встречный ветер, км/ч", "float", display_factor=3.6),
    InputField("Среда и ВПП", "env_crosswind_speed_mps", "Боковой ветер, модуль, км/ч", "float", display_factor=3.6),
    InputField("Среда и ВПП", "env_crosswind_from", "Откуда дует боковой ветер", "choice", ("слева", "справа", "нет")),
    InputField("Среда и ВПП", "env_air_density", "Плотность воздуха, кг/м³", "float"),
    InputField("Среда и ВПП", "env_speed_of_sound", "Скорость звука, км/ч", "float", display_factor=3.6),
    InputField("Среда и ВПП", "ground_type", "Состояние покрытия ВПП", "choice",
               ("сухая", "мокрая", "снег"), ("dry", "wet", "snow")),
    InputField("Среда и ВПП", "ground_rolling_mu_dry", "μ качения, сухая ВПП", "float"),
    InputField("Среда и ВПП", "ground_rolling_mu_wet", "μ качения, мокрая ВПП", "float"),
    InputField("Среда и ВПП", "ground_rolling_mu_snow", "μ качения, снег", "float"),
    InputField("Среда и ВПП", "ground_dry_speed", "Скорости для μ сухой ВПП, км/ч", "list", display_factor=3.6),
    InputField("Среда и ВПП", "ground_dry_mu", "μ сухой ВПП", "list"),
    InputField("Среда и ВПП", "ground_wet_speed", "Скорости для μ мокрой ВПП, км/ч", "list", display_factor=3.6),
    InputField("Среда и ВПП", "ground_wet_mu", "μ мокрой ВПП", "list"),
    InputField("Среда и ВПП", "ground_snow_speed", "Скорости для μ снега, км/ч", "list", display_factor=3.6),
    InputField("Среда и ВПП", "ground_snow_mu", "μ снега", "list"),

    # Аэродинамика
    InputField("Аэродинамика", "aero_alpha_deg", "Таблица α, град", "list"),
    InputField("Аэродинамика", "aero_cl", "Таблица Cᵧ", "list"),
    InputField("Аэродинамика", "aero_cd", "Таблица Cₓ", "list"),
    InputField("Аэродинамика", "alpha_touchdown_deg", "α при касании, град", "float"),
    InputField("Аэродинамика", "alpha_roll_deg", "α на пробеге, град", "float"),
    InputField("Аэродинамика", "hold_alpha_until_nose_touch", "Выдерживать угол атаки до касания носовой", "bool"),
    InputField("Аэродинамика", "alpha_transition_time_s", "Время перехода α, с", "float"),
    InputField("Аэродинамика", "nose_gear_touch_time_s", "Время касания носовой стойки, с", "float"),

    # Торможение
    InputField("Торможение", "main_brake_speed_kmh", "Скорость начала торможения основных, км/ч", "float"),
    InputField("Торможение", "rolling_speed_kmh", "Граница режима качения, км/ч", "float"),
    InputField("Торможение", "brake_pedal_rate_per_second", "Скорость обжатия тормозов, 1/с", "float"),
    InputField("Торможение", "brake_asymmetry", "Асимметрия тормозов, -1..1", "float"),
    InputField("Торможение", "brake_moment_transfer_enabled", "Учитывать момент Fтр·h", "bool"),
    InputField("Торможение", "load_transfer_iterations", "Итераций расчёта нагрузок", "int"),
    InputField("Торможение", "brake_low_speed_taper_enabled", "Снижать торможение на малой скорости", "bool"),
    InputField("Торможение", "brake_low_speed_taper_start_kmh", "Начало снижения торможения, км/ч", "float"),
    InputField("Торможение", "brake_low_speed_taper_end_kmh", "Конец снижения торможения, км/ч", "float"),
    InputField("Торможение", "brake_low_speed_taper_power", "Степень функции снижения торможения", "float"),
    InputField("Торможение", "final_static_stop_point_enabled", "Добавлять точку полной остановки", "bool"),

    # Двигатель
    InputField("Двигатель", "engine_thrust_enabled", "Учитывать тягу", "bool"),
    InputField("Двигатель", "engine_installation_angle_deg", "Угол установки двигателя, град", "float"),
    InputField("Двигатель", "left_engine_thrust_factor", "Коэф. тяги левого двигателя", "float"),
    InputField("Двигатель", "right_engine_thrust_factor", "Коэф. тяги правого двигателя", "float"),
    InputField("Двигатель", "engine_half_spacing_m", "Половина расстояния между двигателями, м", "float"),
    InputField("Двигатель", "engine_thrust_mach", "Таблица числа М для тяги", "list"),
    InputField("Двигатель", "engine_thrust_kgf", "Таблица тяги, кгс", "list"),

    # Парашют
    InputField("Парашют", "plane_has_brake_chute", "Использовать тормозной парашют", "bool"),
    InputField("Парашют", "plane_brake_chute_area", "Площадь парашюта, м²", "float"),
    InputField("Парашют", "plane_brake_chute_cd", "Cₓ парашюта", "float"),
    InputField("Парашют", "chute_deploy_delay_after_nose_touch_s", "Задержка раскрытия после касания носовой, с", "float"),


    # Боковое управление
    InputField("Боковое управление", "lateral_control_enabled", "Включить боковую динамику", "bool"),
    InputField("Боковое управление", "lateral_load_transfer_enabled", "Боковой перенос нагрузки стоек", "bool"),
    InputField("Боковое управление", "directional_controller_enabled", "Разрешить управление направлением", "bool"),
    InputField("Боковое управление", "directional_control_mode", "Режим управления направлением", "choice",
               ("автоматический", "ручной", "выключен"), ("auto", "manual", "off")),
    InputField("Боковое управление", "manual_rudder_deg", "Ручной РН, град", "float"),
    InputField("Боковое управление", "manual_nose_wheel_deg", "Ручное носовое колесо, град", "float"),
    InputField("Боковое управление", "vtail_area_m2", "Площадь киля / ВО, м²", "float"),
    InputField("Боковое управление", "rudder_area_m2", "Площадь руля направления, м²", "float"),
    InputField("Боковое управление", "rudder_max_deflection_deg", "Макс. отклонение руля направления, град", "float"),
    InputField("Боковое управление", "vtail_mac_m", "САХ вертикального оперения, м", "float"),
    InputField("Боковое управление", "x_vtail_mac_m", "X САХ ВО от носа, м", "float"),
    InputField("Боковое управление", "z_vtail_mac_m", "Z САХ ВО от ВПП, м", "float"),
    InputField("Боковое управление", "vtail_x_is_aerodynamic_center", "X ВО задан как центр давления", "bool"),
    InputField("Боковое управление", "vtail_cy_beta_per_rad", "Производная Cᵧ по β для ВО, 1/рад", "float"),
    InputField("Боковое управление", "rudder_cy_delta_per_rad", "Производная Cᵧ по δр для РН, 1/рад", "float"),
    InputField("Боковое управление", "aircraft_side_area_m2", "Боковая площадь самолёта, м²", "float"),
    InputField("Боковое управление", "crosswind_side_force_coeff", "Коэф. боковой силы от ветра", "float"),
    InputField("Боковое управление", "izz_kgm2", "Момент инерции I_z, кг·м²", "float"),
    InputField("Боковое управление", "nose_wheel_steering_enabled", "Подруливание носовой стойкой", "bool"),
    InputField("Боковое управление", "nose_wheel_max_angle_deg", "Макс. угол носового колеса, град", "float"),
    InputField("Боковое управление", "nose_wheel_control_speed_kmh", "Скорость работы подруливания, км/ч", "float"),
    InputField("Боковое управление", "nose_wheel_lateral_mu", "Боковой μ носовой стойки", "float"),
    InputField("Боковое управление", "main_gear_lateral_mu", "Боковой μ основных стоек", "float"),
    InputField("Боковое управление", "tire_peak_grip_factor", "Пиковое сцепление шины / тормозной μ", "float"),
    InputField("Боковое управление", "beta_valid_min_speed_mps", "Мин. скорость достоверного β, км/ч", "float", display_factor=3.6),
    InputField("Боковое управление", "beta_force_limit_deg", "Ограничение β для расчёта сил, град", "float"),
    InputField("Боковое управление", "rudder_full_authority_speed_kmh", "Полная эффективность РН от, км/ч", "float"),
    InputField("Боковое управление", "rudder_zero_authority_speed_kmh", "РН почти неэффективен ниже, км/ч", "float"),
    InputField("Боковое управление", "nose_wheel_full_authority_speed_kmh", "Полная эффективность нос. колеса ниже, км/ч", "float"),
    InputField("Боковое управление", "use_tire_friction_ellipse", "Круг сцепления шин", "bool"),
    InputField("Боковое управление", "yaw_rate_damping_nm_per_rad_s", "Доп. демпфирование ωz, кгс·м/(рад/с)", "float", display_factor=1.0 / 9.80665),
    InputField("Боковое управление", "side_velocity_damping_n_per_mps", "Доп. демпфирование Vᵧ, кгс/(км/ч)", "float", display_factor=1.0 / (9.80665 * 3.6)),
    InputField("Боковое управление", "ctrl_y_gain", "Коэф. управления по боковому уходу", "float"),
    InputField("Боковое управление", "ctrl_vy_gain", "Коэф. управления по боковой скорости", "float"),
    InputField("Боковое управление", "ctrl_heading_gain", "Коэф. управления по курсу", "float"),
    InputField("Боковое управление", "ctrl_yaw_rate_gain", "Коэффициент управления по ωz", "float"),
    InputField("Боковое управление", "ctrl_beta_gain", "Коэффициент управления по β", "float"),
    InputField("Боковое управление", "rudder_rate_limit_deg_s", "Ограничение скорости РН, град/с", "float"),
    InputField("Боковое управление", "nose_wheel_rate_limit_deg_s", "Ограничение скорости носового колеса, град/с", "float"),

    # Расчёт
    InputField("Расчёт", "time_step_s", "Шаг времени, с", "float"),
    InputField("Расчёт", "min_stop_speed_mps", "Минимальная скорость остановки, км/ч", "float", display_factor=3.6),
]


def groups() -> list[str]:
    seen = []
    for field in FIELDS:
        if field.group not in seen:
            seen.append(field.group)
    return seen


# Базовый («основной») набор параметров, видимый по умолчанию. Всё остальное
# относится к расширенным/исследовательским настройкам и прячется под галочкой
# «Показать расширенные параметры». Ни один параметр не удалён — только сгруппирован.
ESSENTIAL_ATTRS = {
    # Самолёт
    "plane_mass_kg", "plane_wing_area", "plane_touchdown_speed_mps", "auto_touchdown_speed",
    # Центровка и геометрия (основное)
    "use_absolute_geometry", "cg_percent_mac",
    # Среда и ВПП (основное)
    "env_headwind_mps", "env_crosswind_speed_mps", "env_crosswind_from", "env_air_density", "ground_type",
    # Аэродинамика
    "aero_alpha_deg", "aero_cl", "aero_cd", "alpha_touchdown_deg", "alpha_roll_deg", "hold_alpha_until_nose_touch",
    "nose_gear_touch_time_s",
    # Торможение (основное)
    "main_brake_speed_kmh", "brake_asymmetry",
    # Двигатель (основное)
    "engine_thrust_enabled",
    # Парашют (основное)
    "plane_has_brake_chute", "plane_brake_chute_area",
    # Боковое управление (основное)
    "lateral_control_enabled", "directional_control_mode", "nose_wheel_steering_enabled",
}


def is_advanced(field: InputField) -> bool:
    """True для расширенных/исследовательских параметров (скрыты по умолчанию)."""
    return field.attr not in ESSENTIAL_ATTRS
