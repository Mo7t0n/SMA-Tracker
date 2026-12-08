"""Constants for the SMA Tracker (Yahoo Finance) integration."""

DOMAIN = "sma_tracker"

CONF_SYMBOL = "symbol"
CONF_NAME = "name"
CONF_SMA_PERIOD = "sma_period"
CONF_SCAN_INTERVAL = "scan_interval"
# Before 0.5.0 one switch turned on both the daily summary and the SMA cross
# signal. Entries that still only have it keep using it for both.
CONF_NOTIFICATION_ENABLED = "notification_enabled"
CONF_SUMMARY_ENABLED = "summary_enabled"
CONF_CROSS_NOTIFICATION_ENABLED = "cross_notification_enabled"
CONF_NOTIFICATION_TIME = "notification_time"
CONF_NOTIFICATION_SERVICE = "notification_service"
CONF_NOTIFICATION_MINIMAL = "notification_minimal"

DEFAULT_SMA_PERIOD = 200
DEFAULT_SCAN_INTERVAL = 60  # minutes
DEFAULT_NOTIFICATION_TIME = "22:00"
DEFAULT_NOTIFICATION_SERVICE = "notify.pushover"
DEFAULT_NOTIFICATION_MINIMAL = False

ATTR_CURRENT_PRICE = "current_price"
ATTR_SMA_VALUE = "sma_value"
ATTR_SYMBOL = "symbol"
ATTR_SMA_PERIOD = "sma_period"
ATTR_CURRENCY = "currency"

YAHOO_CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
YAHOO_INTERVAL = "1d"
