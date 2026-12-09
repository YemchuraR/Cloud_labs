# Навантажувальне тестування (k6)

Сценарій `script.js` моделює профіль навантаження «мало записів, багато читань» (1 `POST /customers` та 9 `GET`-запитів за ітерацію) у 3 фази загальною тривалістю 10 хвилин:
1. Наростання (`ramp-up`): 3 хв від `0` до `N` користувачів.
2. Стале навантаження (`steady state`): 5 хв на рівні `N` користувачів.
3. Спад (`ramp-down`): 2 хв від `N` до `0` користувачів.

## Запуск однією командою

```powershell
k6 run -e BASE_URL="http://$(terraform -chdir=terraform output -raw alb_dns_name)" -e VUS=30 loadtest/script.js
```

## Артефакти

* `results/k6-summary.txt` — текстовий підсумок контрольного прогону (`VUS=30`, 10 хвилин).
* `results/scaling-activities.txt` — журнал подій масштабування ECS з AWS Application Auto Scaling.
