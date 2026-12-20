package main_test

import rego.v1
import data.main.deny

test_public_ssh_is_denied if {
    violations := deny with input as {
        "Resources": {
            "PublicSsh": {
                "Type": "AWS::EC2::SecurityGroup",
                "Properties": {
                    "SecurityGroupIngress": [{
                        "IpProtocol": "tcp",
                        "FromPort": 22,
                        "ToPort": 22,
                        "CidrIp": "0.0.0.0/0"
                    }]
                }
            }
        }
    }
    count(violations) == 1
}

test_port_range_including_ssh_is_denied if {
    violations := deny with input as {
        "Resources": {
            "WideRange": {
                "Type": "AWS::EC2::SecurityGroup",
                "Properties": {
                    "SecurityGroupIngress": [{
                        "IpProtocol": "tcp",
                        "FromPort": 0,
                        "ToPort": 65535,
                        "CidrIp": "0.0.0.0/0"
                    }]
                }
            }
        }
    }
    count(violations) == 2
}

test_public_ipv6_rdp_is_denied if {
    violations := deny with input as {
        "Resources": {
            "PublicRdp": {
                "Type": "AWS::EC2::SecurityGroupIngress",
                "Properties": {
                    "IpProtocol": "tcp",
                    "FromPort": 3389,
                    "ToPort": 3389,
                    "CidrIpv6": "::/0"
                }
            }
        }
    }
    count(violations) == 1
}

test_all_protocols_is_denied_for_both_ports if {
    violations := deny with input as {
        "Resources": {
            "AllTraffic": {
                "Type": "AWS::EC2::SecurityGroup",
                "Properties": {
                    "SecurityGroupIngress": [{
                        "IpProtocol": "-1",
                        "CidrIp": "0.0.0.0/0"
                    }]
                }
            }
        }
    }
    count(violations) == 2
}

test_restricted_ssh_is_allowed if {
    violations := deny with input as {
        "Resources": {
            "RestrictedSsh": {
                "Type": "AWS::EC2::SecurityGroup",
                "Properties": {
                    "SecurityGroupIngress": [{
                        "IpProtocol": "tcp",
                        "FromPort": 22,
                        "ToPort": 22,
                        "CidrIp": "203.0.113.10/32"
                    }]
                }
            }
        }
    }
    count(violations) == 0
}

test_public_https_is_allowed if {
    violations := deny with input as {
        "Resources": {
            "PublicHttps": {
                "Type": "AWS::EC2::SecurityGroup",
                "Properties": {
                    "SecurityGroupIngress": [{
                        "IpProtocol": "tcp",
                        "FromPort": 443,
                        "ToPort": 443,
                        "CidrIp": "0.0.0.0/0"
                    }]
                }
            }
        }
    }
    count(violations) == 0
}
