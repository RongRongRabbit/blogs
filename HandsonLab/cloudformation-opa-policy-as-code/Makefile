.PHONY: test policy-test lint compliant noncompliant

test: policy-test lint compliant noncompliant

policy-test:
	conftest verify --policy policy

lint:
	cfn-lint templates/*.yaml

compliant:
	conftest test templates/compliant.yaml templates/public-web.yaml --policy policy

noncompliant:
	@if conftest test templates/noncompliant.yaml --policy policy; then \
	  echo "ERROR: noncompliant template unexpectedly passed"; exit 1; \
	else \
	  code=$$?; \
	  if [ $$code -eq 1 ]; then echo "Expected policy failure confirmed"; else exit $$code; fi; \
	fi
