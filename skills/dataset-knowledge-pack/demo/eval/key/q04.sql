select max(drug_exposure_end_date - drug_exposure_start_date) from drug_exposure where days_supply = 0;
