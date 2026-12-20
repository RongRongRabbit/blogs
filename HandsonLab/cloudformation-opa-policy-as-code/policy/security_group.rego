package main

import rego.v1

# This PoC handles literal values only. CloudFormation intrinsic functions
# such as !Ref/Fn::If should be normalized before production use.

public_cidr(rule) if {
    rule.CidrIp == "0.0.0.0/0"
}

public_cidr(rule) if {
    rule.CidrIpv6 == "::/0"
}

all_protocols(rule) if {
    sprintf("%v", [rule.IpProtocol]) == "-1"
}

tcp_protocol(rule) if {
    lower(sprintf("%v", [rule.IpProtocol])) == "tcp"
}

includes_port(rule, port) if {
    all_protocols(rule)
}

includes_port(rule, port) if {
    tcp_protocol(rule)
    is_number(rule.FromPort)
    is_number(rule.ToPort)
    rule.FromPort <= port
    rule.ToPort >= port
}

ingress_rules contains item if {
    some resource_name, resource in input.Resources
    resource.Type == "AWS::EC2::SecurityGroup"
    rules := object.get(resource.Properties, "SecurityGroupIngress", [])
    some rule in rules
    item := {"resource_name": resource_name, "rule": rule}
}

ingress_rules contains item if {
    some resource_name, resource in input.Resources
    resource.Type == "AWS::EC2::SecurityGroupIngress"
    item := {"resource_name": resource_name, "rule": resource.Properties}
}

deny contains message if {
    some item in ingress_rules
    public_cidr(item.rule)
    includes_port(item.rule, 22)
    message := sprintf("%s allows SSH (22) from the public internet", [item.resource_name])
}

deny contains message if {
    some item in ingress_rules
    public_cidr(item.rule)
    includes_port(item.rule, 3389)
    message := sprintf("%s allows RDP (3389) from the public internet", [item.resource_name])
}
